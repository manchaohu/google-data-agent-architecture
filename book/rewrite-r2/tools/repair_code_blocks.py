#!/usr/bin/env python3
"""Phase-0 one-off repair of code blocks that the exporter split into one token per line.

Each entry is matched by (file, first non-empty line of the block) and replaced by a hand-reconstructed
body with the same tokens. Two genuine code errors are corrected and noted in the rewrite log:
  * ch10 SQLX config used SQL `--` comments inside the JavaScript config object -> `//`;
  * ch11 SKILL.md and tools.yaml were fenced as `sql` -> `markdown` / `yaml`.
"""

from __future__ import annotations

from pathlib import Path

BOOK = Path(__file__).resolve().parents[2]

REPAIRS = {
    ("chapters/ch07.md", "WITH"): ("sql", """WITH refund_by_line AS (
  SELECT
    line_id,
    SUM(refund_minor) AS refund_minor
  FROM refunds
  GROUP BY line_id
)
SELECT
  CASE WHEN s.sale_date < DATE '2026-07-01' THEN '基期' ELSE '当期' END AS quarter,
  s.product_id,
  SUM(s.discounted_minor - COALESCE(r.refund_minor, 0)) AS net_minor,
  COUNT(*) AS line_count
FROM sales AS s
LEFT JOIN refund_by_line AS r
  ON s.line_id = r.line_id
WHERE s.sale_date >= DATE '2026-04-01'
  AND s.sale_date < DATE '2026-10-01'
  AND s.status = 'completed'
GROUP BY 1, 2"""),
    ("chapters/ch10.md", "config {"): ("sql", """config {
  type: "table",
  schema: "dws_commerce",
  name: "dws_warehouse_daily_net_sales",
  description: "履约中心日净销售额汇总表（强制等待上游结算表全部质量断言通过后才启动构建）",
  bigquery: {
    partitionBy: "accounting_date",
    clusterBy: ["warehouse_id"]
  },
  // 核心工程门禁：强制将上游依赖表（fct_order_settlement）挂载的所有 Assertion 节点
  // 注入为当前表的直接前置依赖；一旦上游任一断言失败，本表自动置为 DISABLED 跳过执行
  dependOnDependencyAssertions: true,
  assertions: {
    uniqueKey: ["accounting_date", "warehouse_id"],
    nonNull: ["accounting_date", "warehouse_id", "net_sales_amount"],
    rowConditions: [
      "net_sales_amount >= 0",
      "return_rate BETWEEN 0 AND 1"
    ]
  }
}

SELECT
  accounting_date,
  warehouse_id,
  COUNT(DISTINCT order_id) AS settled_orders,
  SUM(gross_sales - discount_amount - returned_amount) AS net_sales_amount,
  SAFE_DIVIDE(SUM(returned_amount), SUM(gross_sales)) AS return_rate
FROM
  ${ref("dwd_commerce", "fct_order_settlement")}
WHERE
  is_test_account = FALSE
GROUP BY
  accounting_date,
  warehouse_id"""),
    ("chapters/ch10.md", "-- 利用 BigQuery Time Travel"): ("sql", """-- 利用 BigQuery Time Travel 将被错误工作流覆写的结算表原子还原至工作流启动前（如 2026-10-15 02:00:00 UTC）的快照状态
CREATE OR REPLACE TABLE `my-bi-project.dwd_commerce.fct_order_settlement`
COPY `my-bi-project.dwd_commerce.fct_order_settlement`
FOR SYSTEM_TIME AS OF TIMESTAMP('2026-10-15 02:00:00 UTC');"""),
    ("chapters/ch11.md", "---"): ("markdown", None),
    ("chapters/ch11.md", "sources:"): ("yaml", """sources:
  bq-commerce-prod:
    kind: bigquery
    project: my-bi-project
    location: us

tools:
  query_warehouse_net_sales:
    kind: bigquery-sql
    source: bq-commerce-prod
    description: "按履约中心与会计日期区间查询已结算净销售额与退货率（官方财务锁定口径）"
    parameters:
      - name: warehouse_id
        type: string
        description: "履约中心编码，如 WH_EAST_01"
      - name: start_date
        type: string
        description: "起始会计日期 (YYYY-MM-DD)"
      - name: end_date
        type: string
        description: "结束会计日期 (YYYY-MM-DD)"
    statement: |
      SELECT
        warehouse_id,
        COUNT(DISTINCT order_id) AS settled_orders,
        SUM(gross_sales - discount_amount - returned_amount) AS net_sales_amount,
        SAFE_DIVIDE(SUM(returned_amount), SUM(gross_sales)) AS return_rate
      FROM `my-bi-project.dwd_commerce.fct_order_settlement`
      WHERE accounting_date BETWEEN PARSE_DATE('%Y-%m-%d', @start_date)
                                AND PARSE_DATE('%Y-%m-%d', @end_date)
        AND warehouse_id = @warehouse_id
        AND is_test_account = FALSE
      GROUP BY warehouse_id"""),
    ("chapters/ch12.md", "-- 1. 在订单结算物理表上创建强制行级安全策略"): ("sql", """-- 1. 在订单结算物理表上创建强制行级安全策略（RLS），按区域安全组物理隔离可见行
CREATE OR REPLACE ROW ACCESS POLICY rls_region_isolation
ON `my-bi-project.dwd_commerce.fct_order_settlement`
GRANT TO ('group:sales-east-analysts@example.com')
FILTER USING (region_code = 'EAST');"""),
    ("chapters/ch12.md", "-- 2. 当仅具备 Masked Reader"): ("sql", """-- 2. 当仅具备 Masked Reader 权限的 Agent 查询含 Policy Tag 的买家邮箱列时，
-- BigQuery 在扫描算子层自动返回 SHA-256 脱敏摘要或 NULL，无需改写上层 SQL
SELECT
  region_code,
  buyer_email,  -- 由 Dataplex Policy Tag + DDM 自动脱敏
  SUM(net_sales_amount) AS total_net_sales
FROM
  `my-bi-project.dwd_commerce.fct_order_settlement`
WHERE
  accounting_date BETWEEN '2026-09-01' AND '2026-09-30'
GROUP BY
  region_code,
  buyer_email;"""),
}


def main() -> None:
    done = set()
    for rel in sorted({k[0] for k in REPAIRS}):
        path = BOOK / rel
        lines = path.read_text(encoding="utf-8").split("\n")
        out, i = [], 0
        while i < len(lines):
            if lines[i].startswith("```"):
                j = i + 1
                while not lines[j].startswith("```"):
                    j += 1
                body = lines[i + 1 : j]
                first = next((b for b in body if b.strip()), "").strip()
                key = next((k for k in REPAIRS if k[0] == rel and first.startswith(k[1])), None)
                if key and key not in done:
                    lang, new_body = REPAIRS[key]
                    out += ["```" + lang, *(new_body.split("\n") if new_body else body), "```"]
                    done.add(key)
                else:
                    out += lines[i : j + 1]
                i = j + 1
            else:
                out.append(lines[i])
                i += 1
        path.write_text("\n".join(out), encoding="utf-8")
    missing = set(REPAIRS) - done
    print(f"repaired {len(done)} blocks; missing: {sorted(missing)}")


if __name__ == "__main__":
    main()
