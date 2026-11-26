"""接入决策包（s01-decision-package/v1）的构建、校验与 Markdown 渲染。格式说明见 agent_runs/PACKAGE_SCHEMA.md。"""

from __future__ import annotations

from typing import Any, Dict, List, Optional

from . import BUSINESS_QUESTION
from .probe import ProbeLog, sampling_cost

PACKAGE_VERSION = "s01-decision-package/v2"
LEGACY_VERSION = "s01-decision-package/v1"
DECISIONS = ("ACCEPT", "ACCEPT_WITH_CONDITIONS", "BLOCKED_PENDING_CLARIFICATION", "REJECT")
RELEASE_DECISIONS = ("FORMAL_RELEASE", "DEFER_FORMAL_RELEASE", "BLOCK_FORMAL_RELEASE")
OUTPUT_MODES = ("FORMAL", "CONDITIONAL_TRIAL", "NONE")
RELEASE_EFFECTS = ("BLOCK", "DEFER", "TRIAL_ONLY", "NONE")


def new_source_report(source_id: str) -> Dict[str, Any]:
    return {
        "source_id": source_id,
        "technical_onboarding": {"decision": None, "reason": "", "conditions": []},
        "metric_release": {"decision": None, "output_mode": None, "reason": "", "gating_clarification_ids": []},
        "entities": [], "key_profiles": [], "join_checks": [], "object_decisions": [],
        "metric_candidates": [], "clarifications": [], "blockers": [], "verified_conclusions": [],
    }


class PackageBuilder:
    def __init__(self, strategy: str):
        self.package: Dict[str, Any] = {
            "package_version": PACKAGE_VERSION, "strategy": strategy,
            "business_question": BUSINESS_QUESTION, "sources": [], "claims": [], "notes": "",
        }

    def source(self, source_id: str) -> Dict[str, Any]:
        for s in self.package["sources"]:
            if s["source_id"] == source_id:
                return s
        s = new_source_report(source_id)
        self.package["sources"].append(s)
        return s

    def claim(self, ctype: str, subject: Dict[str, Any], statement: str, evidence: List[str]) -> str:
        cid = f"C{len(self.package['claims']) + 1:03d}"
        self.package["claims"].append({"id": cid, "type": ctype, "subject": subject,
                                       "statement": statement, "evidence": list(evidence)})
        return cid


def validate(package: Dict[str, Any], log: Optional[ProbeLog] = None) -> List[str]:
    errs = []
    version = package.get("package_version")
    if version not in (PACKAGE_VERSION, LEGACY_VERSION):
        errs.append("package_version 错误")
    ids = log.ids() if log else None
    for s in package.get("sources", []):
        sid = s.get("source_id")
        if version == PACKAGE_VERSION:
            to, mr = s.get("technical_onboarding") or {}, s.get("metric_release") or {}
            if to.get("decision") not in DECISIONS:
                errs.append(f"{sid}: technical_onboarding.decision 非法 {to.get('decision')}")
            if mr.get("decision") not in RELEASE_DECISIONS:
                errs.append(f"{sid}: metric_release.decision 非法 {mr.get('decision')}")
            if mr.get("output_mode") not in OUTPUT_MODES:
                errs.append(f"{sid}: metric_release.output_mode 非法 {mr.get('output_mode')}")
            qids = {c.get("id") for c in s.get("clarifications", [])}
            for g in mr.get("gating_clarification_ids", []):
                if g not in qids:
                    errs.append(f"{sid}: gating_clarification_ids 引用了不存在的澄清问题 {g}")
            for c in s.get("clarifications", []):
                if c.get("release_effect") not in RELEASE_EFFECTS:
                    errs.append(f"{sid}: 澄清问题 {c.get('id')} 的 release_effect 非法")
        elif s.get("decision") not in DECISIONS:
            errs.append(f"{sid}: decision 非法 {s.get('decision')}")
        for key in ("join_checks", "object_decisions", "metric_candidates", "clarifications", "entities"):
            for item in s.get(key, []):
                for e in item.get("evidence", []):
                    if ids is not None and e not in ids:
                        errs.append(f"{sid}.{key}: 证据 {e} 不在探查日志中")
    for c in package.get("claims", []):
        for e in c.get("evidence", []):
            if ids is not None and e not in ids:
                errs.append(f"claim {c.get('id')}: 证据 {e} 不在探查日志中")
    return errs


def _yuan(cents: Any) -> str:
    if cents is None:
        return "—"
    try:
        return f"{int(cents) / 100:,.2f}"
    except (TypeError, ValueError):
        return str(cents)


def _c(v: Any) -> str:
    return "—" if v is None else str(v)


def render_markdown(package: Dict[str, Any], log: ProbeLog, title: str) -> str:
    """数据源画像 + 接入建议，面向数据治理团队。"""
    L: List[str] = [f"# {title}", "", f"- 业务需求：{package.get('business_question')}",
                    f"- 探查方式：`{package.get('strategy')}`", f"- 格式：`{package.get('package_version')}`", ""]
    for s in package.get("sources", []):
        sid = s["source_id"]
        cost = sampling_cost(log, sid)
        if package.get("package_version") == PACKAGE_VERSION:
            to, mr = s["technical_onboarding"], s["metric_release"]
            L += [f"## 数据源 `{sid}`", "",
                  f"- **技术接入**：{to['decision']}。{to.get('reason', '')}",
                  f"- **正式指标发布**：{mr['decision']}（输出方式 {mr['output_mode']}）。{mr.get('reason', '')}", ""]
            conditions = to.get("conditions", [])
        else:
            L += [f"## 数据源 `{sid}`：{s.get('decision')}（v1 包，技术接入与正式发布未分开声明）", "",
                  s.get("decision_reason", ""), ""]
            conditions = s.get("conditions", [])
        if conditions:
            L += ["**接入条件**", ""] + [f"- {c}" for c in conditions] + [""]
        if s.get("blockers"):
            L += ["**阻塞项**", ""] + [f"- {b}" for b in s["blockers"]] + [""]
        if s.get("entities"):
            L += ["### 候选实体与粒度", "", "| 表 | 角色 | 粒度 | 证据 |", "| --- | --- | --- | --- |"]
            for e in s["entities"]:
                L.append(f"| `{e['table']}` | {e.get('role', '')} | `{', '.join(e.get('grain') or []) or '—'}` | "
                         f"{', '.join(x.split(':')[-1] for x in e.get('evidence', [])) or '—'} |")
            L.append("")
        if s.get("key_profiles"):
            L += ["### 键覆盖率与重复率", "", "| 表 | 列 | 行数 | 去重数 | 重复率 | 空值 |", "| --- | --- | --- | --- | --- | --- |"]
            for k in s["key_profiles"]:
                L.append(f"| `{k['table']}` | `{', '.join(k['columns'])}` | {_c(k.get('row_count'))} | {_c(k.get('distinct_count'))} | "
                         f"{_c(k.get('duplicate_rate'))} | {_c(k.get('null_count'))} |")
            L.append("")
        if s.get("join_checks"):
            L += ["### 连接倍增对照", "", "| 左表 → 右表 | 连接条件 | 方式 | 左表行数 | 连接后行数 | 金额（前 → 后，元） | 判定 |",
                  "| --- | --- | --- | --- | --- | --- | --- |"]
            for j in s["join_checks"]:
                on = " AND ".join(f"{a}={b}" for a, b in j.get("on", []))
                money = (f"{_yuan(j.get('measure_before'))} → {_yuan(j.get('measure_after'))}"
                         if j.get("measure_after") is not None else "—")
                L.append(f"| `{j['left']}` → `{j['right']}` | `{on}` | {j.get('join_type', 'inner')} | {_c(j.get('rows_left'))} | "
                         f"{_c(j.get('rows_after'))} | {money} | {_c(j.get('verdict'))} |")
            L.append("")
        if s.get("object_decisions"):
            L += ["### 对象级决策", "", "| 表 | 可用于本指标 | 理由 |", "| --- | --- | --- |"]
            for o in s["object_decisions"]:
                L.append(f"| `{o['table']}` | {'是' if o.get('usable_for_metric') else '否'} | {o.get('reason', '')} |")
            L.append("")
        if s.get("verified_conclusions"):
            L += ["### 已验证结论", ""] + [f"- {v['statement']}（{', '.join(x.split(':')[-1] for x in v.get('evidence', []))}）"
                                       for v in s["verified_conclusions"]] + [""]
        if s.get("metric_candidates"):
            L += ["### 指标口径候选（条件试算，业务确认前保留分歧）", ""]
            for m in s["metric_candidates"]:
                L += [f"**{m['candidate_id']}**（{m.get('status')}）：{'；'.join(m.get('assumptions', []))}", ""]
                if m.get("definition"):
                    L += ["声明口径：" + "，".join(f"`{k}={v}`" for k, v in sorted(m["definition"].items())), ""]
                L += ["| 业务线 | 期间 | 净销售额（元） | 用途 |", "| --- | --- | --- | --- |"]
                for v in m.get("values", []):
                    role = "跨期诊断，不进入比较" if v.get("role") == "diagnostic" else "结果"
                    L.append(f"| {v['business_line']} | {v['period']} | {_yuan(v['net_sales_cents'])} | {role} |")
                L.append("")
        if s.get("clarifications"):
            L += ["### 待澄清问题", "", "| 编号 | 主题 | 字段 | 问题 | 备选 | 影响 | 对正式发布的影响 |",
                  "| --- | --- | --- | --- | --- | --- | --- |"]
            for c in s["clarifications"]:
                eff = c.get("release_effect") or ("BLOCK" if c.get("blocking") else "—")
                L.append(f"| {c['id']} | {c.get('topic', '—')} | `{', '.join(c.get('fields', []))}` | {c['question']} | "
                         f"{'；'.join(c.get('options', []))} | {c.get('impact', '')} | {eff} |")
            L.append("")
        L += ["### 抽样成本", "", f"SQL {cost['sql_count']} 次（失败 {cost['sql_errors']}），元数据调用 {cost['metadata_calls']} 次，"
              f"返回行 {cost['rows_returned']}，其中明细样本行 {cost['sample_rows_returned']}。", ""]
    if package.get("notes"):
        L += ["## 备注", "", package["notes"], ""]
    return "\n".join(L)
