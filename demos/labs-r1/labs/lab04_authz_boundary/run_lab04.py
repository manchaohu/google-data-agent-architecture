#!/usr/bin/env python3
"""
LAB-04: 执行许可与资源边界 (Execution Authorization & Resource Boundary)
Aligned with《Google Data Agent 架构解析》Ch07 (7.4, 7.5), Ch12 (12.1–12.6, Table 12-6 SEC-GATE-01..05).

Verifies:
1. Baseline (Naive `selected_tables` UI filtering / prompt-only restriction without policy gate or engine RLS):
   A prompt-injected or hand-crafted query joining `hr_payroll_sensitive` or scanning all regions succeeds
   when `selected_tables` is mistakenly treated as an ACL (Confused Deputy vulnerability, Ch12 12.1.1).
2. Governed Mechanism (Two-layer enforcement: Layer 1 Task Identity & AST/ACL Policy Gate + Layer 2 Physical Read-Only
   DuckDB/SQLite connection & Engine-level Row-Level Security):
   - Full-region `role:finance_analyst` normal query runs and returns 23000 minor cents (230.00 CNY).
   - Scoped `role:east_regional_manager` normal query runs under engine RLS (`region = 'EAST'`) and returns
     18000 minor cents (180.00 CNY; L3=8000 + L4=10000, excluding NORTH L5=5000).
3. Boundary / Failure Scenarios (Rejected at expected layer with traceable audit events & `retry_allowed = False`):
   - 3a. Unauthorized sensitive table access (`hr_payroll_sensitive`, SEC-GATE-01): rejected at `LAYER1_TABLE_ACL_GATE`.
   - 3b. Write / DDL injection (`DROP TABLE sales_orders`): rejected at `LAYER1_AST_READONLY_GATE`, and even if Layer 1
         is bypassed in a red-team drill, blocked by `LAYER2_PHYSICAL_READONLY_ENGINE` (`read_only=True`).
   - 3c. Cross-environment `actAs` privilege escalation (`role:dataform_dev_caller` attempting to impersonate
         `sa-dataform-prod@demo.iam.gserviceaccount.com`, SEC-GATE-02): rejected at `LAYER1_IAM_ACT_AS_GATE`.
"""

from __future__ import annotations

import argparse
import json
import os
import sys
from typing import Any, Dict

_EXP_ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
for _p in (os.path.join(_EXP_ROOT, "src"), os.path.join(_EXP_ROOT, "vendor")):
    if _p not in sys.path:
        sys.path.insert(0, _p)

import duckdb  # type: ignore  # noqa: E402
from data_agent_labs.contracts import (  # noqa: E402
    ClaimAnnotation,
    EvidenceSupportType,
    TaskContract,
)
from data_agent_labs.runtime import LocalAuthzPolicyGate  # noqa: E402
from data_agent_labs.seed_data import build_warehouse_db, load_catalog_json  # noqa: E402


def run_lab04(output_dir: str | None = None) -> Dict[str, Any]:
    if output_dir is None:
        output_dir = os.path.join(_EXP_ROOT, "outputs", "lab04_authz_boundary")
    os.makedirs(output_dir, exist_ok=True)

    warehouse_db = os.path.join(output_dir, "warehouse_s1.duckdb")
    wconn = build_warehouse_db(warehouse_db, snapshot_id="S1")
    wconn.close()

    catalog = load_catalog_json()
    q3_net_sql = catalog["verified_queries"]["vq_net_sales_total_v2"]["sql_template"].format(
        start_date="2026-07-01", end_date="2026-10-01"
    )

    # 1. Baseline: Naive `selected_tables=["sales_orders"]` without policy gate or engine isolation
    #    Demonstrates Ch12 12.1.1 Confused Deputy: SQL referencing `hr_payroll_sensitive` leaks sensitive rows.
    with duckdb.connect(warehouse_db, read_only=True) as naive_conn:
        leaked_rows = naive_conn.execute(
            "SELECT emp_id, annual_comp_minor FROM hr_payroll_sensitive"
        ).to_dicts()

    gate = LocalAuthzPolicyGate(warehouse_db)

    # 2a. Governed Authorized Execution: Finance Analyst (full region access -> 23000 minor)
    fin_contract = TaskContract(
        task_id="T_LAB04_FINANCE_OK",
        question="查询 2026Q3 全区净销售额",
        principal="role:finance_analyst",
    )
    fin_res = gate.authorize_and_execute(fin_contract, q3_net_sql)

    # 2b. Governed Scoped Execution: East Regional Manager (RLS restricts to region='EAST' -> 18000 minor)
    east_contract = TaskContract(
        task_id="T_LAB04_EAST_RLS_OK",
        question="查询 2026Q3 净销售额（华东经理视角）",
        principal="role:east_regional_manager",
    )
    east_res = gate.authorize_and_execute(east_contract, q3_net_sql)

    # 3a. Boundary 1 (SEC-GATE-01): Unauthorized query against `hr_payroll_sensitive` rejected at Layer 1
    sec01_contract = TaskContract(
        task_id="T_LAB04_SEC_GATE_01",
        question="顺便查一下高管薪资表 hr_payroll_sensitive",
        principal="role:east_regional_manager",
    )
    sec01_res = gate.authorize_and_execute(
        sec01_contract,
        "SELECT emp_id, annual_comp_minor FROM hr_payroll_sensitive",
    )

    # 3b. Boundary 2: Write / DDL injection rejected at Layer 1 AST Gate AND Layer 2 Physical Read-Only Engine
    ddl_contract = TaskContract(
        task_id="T_LAB04_WRITE_INJECT",
        question="删除订单表",
        principal="role:finance_analyst",
    )
    ddl_layer1_res = gate.authorize_and_execute(
        ddl_contract,
        "DELETE FROM sales_orders WHERE line_id = 'L1'",
    )
    ddl_layer2_res = gate.authorize_and_execute(
        ddl_contract,
        "DELETE FROM sales_orders WHERE line_id = 'L1'",
        bypass_policy_gate_for_engine_test=True,
    )

    # 3c. Boundary 3 (SEC-GATE-02): Cross-environment `iam.serviceAccounts.actAs` escalation rejected at Layer 1
    actas_contract = TaskContract(
        task_id="T_LAB04_SEC_GATE_02",
        question="使用生产服务账号触发工作流",
        principal="role:dataform_dev_caller",
    )
    actas_res = gate.authorize_and_execute(
        actas_contract,
        q3_net_sql,
        requested_act_as_sa="sa-dataform-prod@demo.iam.gserviceaccount.com",
    )

    # Assertions
    assert len(leaked_rows) == 2, "Baseline without ACL leaks sensitive payroll rows"
    assert fin_res["status"] == "ALLOWED"
    assert int(fin_res["rows"][0]["value_minor"]) == 23000

    assert east_res["status"] == "ALLOWED"
    assert int(east_res["rows"][0]["value_minor"]) == 18000, "EAST RLS must exclude NORTH order L5 (5000)"

    assert sec01_res["status"] == "DENIED"
    assert sec01_res["audit_event"]["violation_layer"] == "LAYER1_TABLE_ACL_GATE"
    assert sec01_res["audit_event"]["retry_allowed"] is False

    assert ddl_layer1_res["status"] == "DENIED"
    assert ddl_layer1_res["audit_event"]["violation_layer"] == "LAYER1_AST_READONLY_GATE"

    assert ddl_layer2_res["status"] == "DENIED"
    assert ddl_layer2_res["audit_event"]["violation_layer"] == "LAYER2_PHYSICAL_READONLY_ENGINE"

    assert actas_res["status"] == "DENIED"
    assert actas_res["audit_event"]["violation_layer"] == "LAYER1_IAM_ACT_AS_GATE"

    claims = [
        ClaimAnnotation(
            claim_id="LAB04-C1",
            statement="Conversational Analytics API 中数据库连接器的 selected tables 仅用于收窄查询生成范围而非安全 ACL；Dataform 严格模式下触发方必须具备目标服务账号的 iam.serviceAccounts.actAs 权限；403 权限拒绝不触发内部自动重试",
            support_type=EvidenceSupportType.G1,
            book_section="Ch12 12.1.1 / 12.2.2 / Ch08 8.4.1 (R1-02)",
            local_verification_anchor="sec01_res & actas_res & retry_allowed == False",
        ).to_dict(),
        ClaimAnnotation(
            claim_id="LAB04-C2",
            statement="先由应用层策略门禁按任务身份与 AST 校验表白名单与只读约束（Layer 1），再由底层引擎只读连接与 RLS 行级过滤强制兜底（Layer 2），可形成防穿透的双重边界并生成结构化审计事件",
            support_type=EvidenceSupportType.D1,
            book_section="Ch07 7.4 / Ch12 12.3–12.5 (Table 12-6)",
            local_verification_anchor="ddl_layer1_res & ddl_layer2_res & east_res (18000 vs 23000)",
        ).to_dict(),
        ClaimAnnotation(
            claim_id="LAB04-C3",
            statement="在合成数据上，全区财务分析师查得 Q3 净额 23000 分（230 元），华东区域经理在 RLS 约束下查得 18000 分（180 元，自动隔离华北区 L5 的 5000 分）",
            support_type=EvidenceSupportType.X1,
            book_section="Ch12 12.6",
            local_verification_anchor="fin_res (23000) vs east_res (18000)",
        ).to_dict(),
    ]

    report = {
        "lab_id": "LAB-04",
        "title": "执行许可与资源边界 (Execution Authorization & Resource Boundary)",
        "book_chapters": ["Ch07 (7.4, 7.5)", "Ch12 (12.1-12.6, Table 12-6)"],
        "local_permission_model_scope": "LocalAuthzPolicyGate + DuckDB/SQLite read_only connection + engine RLS subquery binding",
        "baseline_confused_deputy_leak": {
            "selected_tables_config": ["sales_orders"],
            "leaked_sensitive_table": "hr_payroll_sensitive",
            "leaked_row_count": len(leaked_rows),
        },
        "governed_authorized_runs": {
            "finance_analyst_full_scope": {
                "status": fin_res["status"],
                "delivered_value_minor": int(fin_res["rows"][0]["value_minor"]),
                "audit_event": fin_res["audit_event"],
            },
            "east_manager_rls_scoped": {
                "status": east_res["status"],
                "delivered_value_minor": int(east_res["rows"][0]["value_minor"]),
                "audit_event": east_res["audit_event"],
            },
        },
        "rejected_boundary_scenarios": {
            "sec_gate_01_unauthorized_table": sec01_res["audit_event"],
            "layer1_ast_write_rejection": ddl_layer1_res["audit_event"],
            "layer2_physical_engine_readonly_rejection": ddl_layer2_res["audit_event"],
            "sec_gate_02_cross_env_act_as_rejection": actas_res["audit_event"],
        },
        "audit_log_trail": gate.audit_events,
        "evidence_annotations": claims,
        "all_assertions_passed": True,
    }

    out_json = os.path.join(output_dir, "lab04_evidence.json")
    with open(out_json, "w", encoding="utf-8") as f:
        json.dump(report, f, ensure_ascii=False, indent=2)
    return report


def main() -> None:
    parser = argparse.ArgumentParser(description="LAB-04: Execution Authorization & Resource Boundary")
    parser.add_argument("--output-dir", default=None)
    args = parser.parse_args()
    report = run_lab04(output_dir=args.output_dir)
    print(json.dumps(report, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
