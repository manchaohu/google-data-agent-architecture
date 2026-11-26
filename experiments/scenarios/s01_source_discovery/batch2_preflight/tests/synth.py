"""合成受控数据：覆盖截止日前、当日、次日的贷项。

与 D2-S2 无关：表名、列名、日期和金额都另取，不复用首批盲测的任何具体值。
口径（请求里声明，测试里复用同一套）：
- 截止日 2026-06-30（含当日）。
- 比较 2026Q1 与 2026Q2（自然季度），贷项按原发票季度归属（ORIGINAL_DOC_PERIOD）。
- 净额 = 发票行不含税额 − 折扣 − 有效贷项不含税额（gross − tax）。
- 只计 FINAL 发票与 APPLIED 贷项。

受控贷项：
- CRB  原发票 Q2、过账 2026-06-20（截止日前，应计入）
- CRON 原发票 Q2、过账 2026-06-30（截止日当日，应计入）     <- 口径内，变异它汇总应变化
- CRAF 原发票 Q2、过账 2026-07-01（截止日次日，应排除）     <- 口径外，变异它汇总不应变化
"""

CUTOFF = "2026-06-30"

WORLD = {
    "source_id": "synth_ar",
    "tables": {
        "inv_head": {
            "columns": [["site", "VARCHAR"], ["inv_id", "VARCHAR"], ["inv_date", "VARCHAR"],
                        ["acct", "VARCHAR"], ["inv_state", "VARCHAR"]],
            "rows": [
                ["N", "F100", "2026-02-10", "AC1", "FINAL"],   # Q1
                ["N", "F200", "2026-05-12", "AC1", "FINAL"],   # Q2
                ["N", "F300", "2026-06-05", "AC2", "FINAL"],   # Q2
                ["N", "F400", "2026-05-20", "AC1", "DRAFT"],   # 非 FINAL，应排除
            ],
        },
        "inv_line": {
            "columns": [["site", "VARCHAR"], ["inv_id", "VARCHAR"], ["ln", "INTEGER"],
                        ["excl_minor", "BIGINT"], ["disc_minor", "BIGINT"]],
            "rows": [
                ["N", "F100", 1, 10000, 0],
                ["N", "F200", 1, 30000, 2000],
                ["N", "F300", 1, 20000, 0],
                ["N", "F400", 1, 9999, 0],   # DRAFT 发票行
            ],
        },
        "credit": {
            "columns": [["memo", "VARCHAR"], ["site", "VARCHAR"], ["inv_id", "VARCHAR"], ["ln", "INTEGER"],
                        ["posted_on", "VARCHAR"], ["gross_minor", "BIGINT"], ["tax_minor", "BIGINT"],
                        ["credit_state", "VARCHAR"]],
            "rows": [
                ["CRB",  "N", "F200", 1, "2026-06-20", 1130, 130, "APPLIED"],  # 截止日前，口径内
                ["CRON", "N", "F200", 1, "2026-06-30", 2260, 260, "APPLIED"],  # 截止日当日，口径内
                ["CRAF", "N", "F300", 1, "2026-07-01", 1130, 130, "APPLIED"],  # 截止日次日，口径外
                ["CRDR", "N", "F300", 1, "2026-06-10", 1000, 0,  "DRAFT"],     # 非 APPLIED，应排除
            ],
        },
    },
}

# 口径内有效贷项净额：CRB(1130-130=1000) + CRON(2260-260=2000) = 3000，均属 AC1。
# AC1 Q2 发票净额：F200 行 30000-2000 = 28000。正确净额 = 28000 - 3000 = 25000。
# AC2 Q2：F300 20000；CRAF 属截止日后应排除，正确净额 = 20000。
# 若错误地纳入 CRAF(1130-130=1000)，AC2 Q2 会变成 19000（错误）。

# 旧式（有缺陷）SQL：按客户分群与季度求净额，贷项只过滤 APPLIED，漏掉 posted_on 截止日条件。
OLD_SQL = """
WITH ch AS (
  SELECT h.acct, CASE WHEN h.inv_date < '2026-04-01' THEN '2026Q1' ELSE '2026Q2' END q,
         SUM(l.excl_minor - l.disc_minor) c
  FROM inv_head h JOIN inv_line l ON h.site=l.site AND h.inv_id=l.inv_id
  WHERE h.inv_state='FINAL' GROUP BY 1,2),
cr AS (
  SELECT h.acct, CASE WHEN h.inv_date < '2026-04-01' THEN '2026Q1' ELSE '2026Q2' END q,
         SUM(c.gross_minor - c.tax_minor) cn
  FROM credit c JOIN inv_head h ON c.site=h.site AND c.inv_id=h.inv_id
  WHERE h.inv_state='FINAL' AND c.credit_state='APPLIED' GROUP BY 1,2)
SELECT ch.acct, ch.q, SUM(ch.c) - COALESCE(SUM(cr.cn),0) net
FROM ch LEFT JOIN cr ON ch.acct=cr.acct AND ch.q=cr.q
GROUP BY 1,2 ORDER BY 1,2
"""

# 修正 SQL：在贷项上加已确认截止日条件 posted_on <= 截止日。
FIXED_SQL = OLD_SQL.replace(
    "AND c.credit_state='APPLIED' GROUP BY 1,2)",
    "AND c.credit_state='APPLIED' AND c.posted_on <= '2026-06-30' GROUP BY 1,2)",
)


def caliber():
    return {"cutoff_date": CUTOFF, "cutoff_inclusive": True,
            "period_attribution": "ORIGINAL_DOC_PERIOD",
            "comparison_window": ["2026Q1", "2026Q2"]}


def cutoff_probe():
    """受控回放输入：指明哪条是截止日后、哪条是截止日当日口径内，以及变异金额列和增量。

    date_col 声明边界样本所在表的日期列，供核验侧按已确认截止日独立判定样本窗口，
    不盲信调用方给的 after_cutoff / on_cutoff_in_window 标签。
    """
    return {
        "world": WORLD,
        "amount_col": "gross_minor",
        "date_col": {"table": "credit", "column": "posted_on"},
        "after_cutoff": {"table": "credit", "match": {"memo": "CRAF"}},
        "on_cutoff_in_window": {"table": "credit", "match": {"memo": "CRON"}},
        "delta": 500000,
    }


def amount_snapshot():
    """金额证据回放输入：在该快照上执行候选 SQL，输出列按 dims+measure 映射，逐格对照提交金额。

    与 cutoff 的合成变异回放分开：这里用「真实候选金额对照」的数据快照（此处即 WORLD 本身，
    但语义上代表候选声称所依据的原始快照 / 可验证探查结果）。
    """
    return {
        "world": WORLD,
        "result_mapping": {"business_line_col": "acct", "period_col": "q", "amount_col": "net"},
    }
