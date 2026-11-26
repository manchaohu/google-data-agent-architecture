#!/usr/bin/env python3
"""R2 全书改写自检脚本（只依赖 Python 3.8+ 标准库）。

用法：
    python tools/check_r2.py --book book --facts facts [--claims facts/claims_r2.tsv] [--out report.md]

在任务包根目录运行时，参数都可以省略。脚本只做报告，不修改任何文件。
检查范围：书前页、篇首页、附录（appendices/）与各章，参考资料一节也查残留与事实。
输出分三级：
    ERROR  必须修正（术语、事实、残留、引用）
    WARN   需要复查（文风指标越界、可能丢失的论断）
    INFO   统计数据
"""

from __future__ import annotations

import argparse
import csv
import re
import sys
from collections import Counter, defaultdict
from pathlib import Path

# ---------------------------------------------------------------- 阈值
# 文风阈值。R1.1 原稿的问题是句子太长；Kiro 的 ch09 试写稿的问题是像技术文档
# （列表和表格过多、段落过碎、句子机械地短）。两端都要拦。
TH = {
    "avg_sentence_min": 30,      # 平均句长下限（字）。低于此值通常是碎句、清单体
    "avg_sentence_max": 65,      # 平均句长上限（字）
    "over_100_max": 8,           # 每章超过 100 字的句子数上限
    "over_150_max": 0,
    "list_share_max": 0.20,      # 列表项字数 / 正文字数
    "short_para_share_max": 0.35,  # 单句段落占全部散文段落的比例上限
    "para_avg_min": 120,         # 散文段落平均字数下限
    "tables_per_10k_max": 2.5,   # 每万字表格数上限
    "heading_max_chars": 22,     # 标题（去掉编号）字数上限
    "absolute_words_max": 3,     # 每章"绝不、严禁"等绝对化用词上限
    "tags_per_1k_max": 2.0,      # 每千字证据标签数上限
    "semicolons_per_1k_max": 4.0,  # 每千字分号数上限（原稿约 1–3）
    "bold_per_1k_max": 2.0,      # 每千字加粗片段数上限
    # 全书篇幅：各章正文 + 表格的非空白字符数（不含代码块、参考资料）。
    # R1.1 原稿按此口径约 29.8 万字（README 中的"39 万字"是含空白与英文的旧口径）。
    "book_chars_min": 210000,
    "book_chars_max": 260000,
}

# ---------------------------------------------------------------- 词表
ARTIFACTS = {
    "修订行": r"定点修订\s*v\d",
    "DDIA 标签": r"DDIA",
    "批次号": r"对应批次|R1-P0\d-B0\d",
    "评审裁决号": r"R1-0\d",
    "资产状态": r"本次新增|原稿精绘|任务说明中概称|零丢失",
    "Drive 链接": r"drive\.google|docs\.google\.com/(?:document|spreadsheets)",
    "视觉资产行": r"视觉资产与高清图库",
    "导出转义": r"\\[_+=\-\[\]>.:!&)$]",
    "Kiro 样章套话": r"回答一个问题|检查(?:两|三|四)件事",
    "工程日志用语": r"google_api_calls|agent_runs|出版总装|工程对比表|全量配图",
    "日文假名": r"[\u3041-\u309F\u30A1-\u30FA\u30FC-\u30FF]",
}
# 参考资料一节也要检查的残留（DDIA 等可能是合法的文献名，不在此列）。
REFS_ARTIFACTS = {"Drive 链接", "导出转义", "工程日志用语", "日文假名"}
# 出现即 WARN 的写法。
FORMAT_WARNS = {
    "LaTeX 公式（确认排版支持，否则改为普通文本，如 3^3 = 27）": r"\$[^$\s][^$\n]{0,30}[\^\\=][^$\n]{0,30}\$",
}

# 证据标签只能写成单个全角方括号［G1］，并列时写［G1］［D1］。
TAG_VARIANTS = {
    "一个括号里放多个标签或限定词（如［G1, D1］［G1/Preview］）": r"［(?:G1|G2|X1|D1|U)\s*[,，/、;；]",
    "半角方括号标签 [G1]": r"(?<![［`A-Za-z0-9_])\[(?:G1|G2|X1|D1|U)\](?!\()",
    "圆括号标签（G1）": r"[（(](?:G1|G2|X1|D1|U)[）)]",
}
# 证据标签的字母不能再用作别的编号（原稿有"门禁 G1–G4"、"冲突模式 D1–D4"）。
# 只用 ASCII 做边界：Python 的 \w 包含汉字，"门禁G1" 会被漏掉。
TAG_LETTER_REUSE = r"(?<![［A-Za-z0-9_\-.])(?:G[1-4]|D[1-4]|X1)(?![］A-Za-z0-9_])"
# 讲解标签体系本身时（"证据标签 D1"）不算复用。
TAG_META_CONTEXT = r"标签|标注|证据等级|证据分级"

# 繁体残字（原稿 ch13 有"兩種"）。只收简体中不用的字。
TRADITIONAL_CHARS = "兩們這個來說為與對從還實際數據開發應變關點時間網絡處經過標準質寫讀"

# 单一归属（README 2.1）。非归属章出现次数超过上限时 WARN。
OWNERSHIP = {
    "selected tables 不是 ACL": (r"selected\s*tables|选定表", "ch12"),
    "DataResult 3 MB 上限": (r"3,000,000|3\s*MB", "ch07"),
    "schema 流与原生 Python 停用": (r"schema\s*流|analysis\.python", "ch07"),
    "CA API 四种上下文模式": (r"inlineContext|DataAgentContext", "ch06"),
}
OWNERSHIP_MAX_ELSEWHERE = 2

# 全书至少出现一次的已核实事实（key_facts.md）。第 1 轮新稿全部缺失。
REQUIRED_FACTS = {
    "F02 Agent 级计费上限 big_query_max_billed_bytes": r"big_query_max_billed_bytes",
    "F03 CA API 作业标签 ca-bq-job": r"ca-bq-job",
    "F04 DAK 仓库 data-agent-kit-plugin": r"data-agent-kit-plugin",
    "F05 MCP 规范版本 2026-07-28": r"2026-07-28",
    "F08 服务账号字段 invocationConfig.serviceAccount": r"invocationConfig\.serviceAccount",
}

# 基线（baseline.md）废弃的写法。出现即 ERROR。
BANNED_TERMS = [
    "PRELIMINARY_RELEASED", "FORMAL_RELEASED", "PASSED_FORMAL", "PASSED_PRELIMINARY",
    "EXPLORATORY_PREVIEW", "PRODUCTION_COMMITTED", "LATE_REFUND_INGESTION",
    "METRIC_UPGRADE", "PENDING_VERIFICATION", "REJECTED_BY_AUTH", "REJECTED_BY_POLICY",
    "EXECUTING", "BLOCKED_DEFECT", "BLOCKED_RECON_MISMATCH", "READINESS_VERIFIED",
    "allowed_write_targets", "time_window", "resource_budget", "parent_session_id",
    "PRELIMINARY_VIEW", "DATA_COMPLETION_REVISION", "net_gmv", "sales_amount",
    "证据图谱", "回执账本", "预写式观察账本", "结果重述账本", "Task Contract",
    "Dataplex Universal Catalog 中", "Dataplex Catalog",
]
# `RESTATED` 只允许作为被否定的旧写法出现；正文中出现即报。
BANNED_REGEX = {
    "RESTATED 作为状态值": r"(?<![A-Z_])RESTATED(?![A-Z_])",
    "L 编号用于非核验层（五层契约/质量四层等）": r"(?:五层|四层)[^。\n]{0,12}L1\s*[–\-~至]\s*L[45]",
    "SKILL.md L1/L2/L3": r"SKILL\.md[^。\n]{0,20}L[123]",
    "冲突模式 D1–D4": r"D1\s*[–\-]\s*D4",
}

# 已核实的事实错误（ledger/key_facts.md 的 F 项）。出现即 ERROR。
# 匹配前先把"2026 年 3 月 30 日"统一成"2026-03-30"（原稿 ch06 用的就是中文日期）。
# 值可以是 (模式, 排除模式)：匹配处前后 30 字内出现排除模式时不报，用于"原名 xxx"这类合法提及。
FACT_ERRORS = {
    # 2026-03-30 本身是合法日期（新增数据源、ca-bq-job 标签），只在与 schema 流、Python 停用、
    # deleteConversation 同句时报错。
    "F01 schema 流移除与 Python 停用的日期应为 2026-02-11":
        r"(?:schema|[Pp]ython)[^。\n]{0,60}2026-03-30|2026-03-30[^。\n]{0,60}(?:schema|[Pp]ython)",
    "deleteConversation 发布于 2025-10-21":
        r"deleteConversation[^。\n]{0,40}2026-03-30|2026-03-30[^。\n]{0,40}deleteConversation",
    "F10 dryRun 字段是 configuration.dryRun": r"configuration\.query\.dryRun",
    "F08 WorkflowConfig 没有 serviceAccount": r"WorkflowConfig\.serviceAccount",
    "F08 服务账号解析只有三级": r"(?:四级|4\s*级)[^。\n]{0,20}(?:服务账号|优先级)",
    "F06 A2A v1.0 方法名": r"tasks/send",
    "F06 A2A 当前为 v1.0": r"A2A\s*(?:协议\s*)?v?0\.3",
    "F06 Agent Card 路径为 /.well-known/agent-card.json": r"\.well-known/agent\.json",
    "F05 MCP 规范版本": r"2025-03-26",
    "F05 MCP 规范版本应统一为 2026-07-28":
        r"MCP[^。\n]{0,40}2025-(?:06-18|11-25)|2025-(?:06-18|11-25)[^。\n]{0,20}(?:规范|MCP)",
    "F11 仓库已更名为 googleapis/mcp-toolbox": (r"genai-toolbox", r"原名|更名|旧名|改名|重定向"),
    "F12 官方名称为 DataAgentContext": r"DataAgentReference",
    "F15 lookupContext 超限的错误码未公开":
        r"HTTP\s*400[^。\n]{0,20}越界|(?:10\s*个资源|resources)[^。\n]{0,60}HTTP\s*400",
    "F17 会话日志表没有 user_question、thumbs_up_down 列": r"user_question|thumbs_up_down",
    "Dataform ReleaseConfig 字段是 gitCommitish": r"releaseCommitish",
    "Dataform API 字段是 incrementalTableConfig.uniqueKeyParts": r"incrementalTableConfig\.uniqueKey(?!Parts)",
    "DAK 第 1 轮编造项（与 dak_fact_sheet.md 冲突）":
        r"dc569bb|gemini-extension\.json|genai-toolbox\s+--prebuilt|\bdak-bq\b|"
        r"GoogleCloudPlatform/data-agent-kit(?!-plugin)|dataproc-troubleshooting",
    "DAK 应为 15 个 MCP 服务器、41 个 Skills": r"(?:5|五)\s*类\s*(?:MCP\s*)?连接器|(?:16|十六)\s*个[^。\n]{0,10}[Ss]kills?",
    "重试放大应为 3^3 = 27 或 4^3 = 64（基线 7.4）": r"3\s*[×xX*]\s*3\s*=\s*9\b",
    "250 相对 230 的差额应为 −20 元": r"[+＋]\s*20\s*元",
    "DAK 版本应为 1.3.0": r"(?:DAK|Data Agent Kit)[^。\n]{0,30}1\.2\.0",
    "ADK SequentialAgent 等已弃用，须说明": r"SequentialAgent(?![^。\n]*(?:弃用|deprecated|Workflow))",
}

# 需要人工判断的事实点。出现即 WARN。
FACT_WARNS = {
    "浮点容差：主算例要求整数分严格相等，仅评估 SQL 等价时可用容差": r"10\s*\^\s*[-−]\s*6|10⁻⁶|ε\s*=",
    "listMessages 上限 1,000 无法在发布说明中核实，删除或标［U］": r"listMessages[^。\n]{0,40}1,?000",
    "QueryData 无法在发布说明中核实，须附官方 URL 或标［U］": r"QueryData",
    "F13 统一为“数据质量扫描结果”；Scorecard 只用于 Dataform 测试": r"评分卡|Scorecard",
    "F09 dependOnDependencyAssertions 是 SQLX config 设置，不是调用参数": (
        r"(?:workflowInvocations\.create|[Ii]nvocationConfig)[^。\n]{0,60}dependOnDependencyAssertions",
        r"不含|没有|不是|并非|而是"),
    "依赖失败的动作状态是 SKIPPED，DISABLED 是人为禁用": r"(?:依赖|上游)[^。\n]{0,30}DISABLED",
    "24 小时过期只针对工作区编译结果，发布配置当前指向的结果不过期":
        r"(?:所有|一切|全部)[^。\n]{0,20}CompilationResult[^。\n]{0,40}24\s*小时|CompilationResult\s*自创建[^。\n]{0,20}24",
}


def norm_dates(text: str) -> str:
    return re.sub(r"(\d{4})\s*年\s*(\d{1,2})\s*月\s*(\d{1,2})\s*日",
                  lambda m: f"{m.group(1)}-{int(m.group(2)):02d}-{int(m.group(3)):02d}", text)

ABSOLUTE_WORDS = r"绝不|严禁|100%|致命|彻底|铁律|灾难性|绝对|永远"
TAG_RE = re.compile(r"［(G1|G2|X1|D1|U)］")
CITE_RE = re.compile(r"［(\d{1,3})］")


# ---------------------------------------------------------------- 解析
def split_refs(text: str):
    m = re.search(r"\n#{0,3}\s*\**参考资料\**\s*\n", text)
    return (text[: m.start()], text[m.end():]) if m else (text, "")


def strip_code(text: str) -> str:
    return re.sub(r"```.*?```", "", text, flags=re.S)


def blocks(body: str):
    """把正文切成块：('heading'|'table'|'list'|'para'|'other', 文本)。"""
    out, cur, kind = [], [], None

    def flush():
        nonlocal cur, kind
        if cur:
            out.append((kind, "\n".join(cur)))
        cur, kind = [], None

    for line in body.split("\n"):
        s = line.strip()
        if not s:
            flush()
            continue
        if s.startswith("#"):
            flush(); out.append(("heading", s)); continue
        if s.startswith("|"):
            k = "table"
        elif re.match(r"^([-*+]|\d+[.、)])\s", s) or (kind == "list" and line.startswith((" ", "\t"))):
            k = "list"
        elif s.startswith(("![", "*图", "**图", "**表", ">")):
            k = "other"
        else:
            k = "para"
        if kind not in (None, k):
            flush()
        kind = k
        cur.append(s)
    flush()
    return out


def sentences(text: str):
    # 分号不算句末：上一轮交付曾用"；"替换逗号来压低句长指标。
    parts = re.split(r"[。！？]\s*|\n", text)
    return [p.strip() for p in parts if len(p.strip()) > 5]


def cjk_len(text: str) -> int:
    t = re.sub(r"`[^`]*`", "X", text)
    t = re.sub(r"\[([^\]]*)\]\([^)]*\)", r"\1", t)
    return len(re.sub(r"\s", "", t))


# ---------------------------------------------------------------- 检查
def check_chapter(name: str, text: str, R):
    body, refs = split_refs(text)
    body_nc = strip_code(body)
    bl = blocks(body_nc)
    paras = [b for k, b in bl if k == "para"]
    lists = [b for k, b in bl if k == "list"]
    tables = [b for k, b in bl if k == "table"]
    prose = "\n".join(paras + lists)
    sents = sentences(prose)
    chars = cjk_len(prose)
    para_sents = [len(sentences(p)) for p in paras]

    st = {
        "chars": chars,
        "chars_with_tables": chars + cjk_len("\n".join(tables)),
        "avg_sentence": round(sum(map(len, sents)) / len(sents), 1) if sents else 0,
        "over_100": sum(len(s) > 100 for s in sents),
        "over_150": sum(len(s) > 150 for s in sents),
        "list_share": round(cjk_len("\n".join(lists)) / chars, 3) if chars else 0,
        "short_para_share": round(sum(n <= 1 for n in para_sents) / len(paras), 3) if paras else 0,
        "para_avg": round(cjk_len("\n".join(paras)) / len(paras)) if paras else 0,
        "tables": len(tables),
        "tables_per_10k": round(len(tables) / chars * 10000, 2) if chars else 0,
        "tags": len(TAG_RE.findall(body_nc)),
    }
    st["tags_per_1k"] = round(st["tags"] / chars * 1000, 2) if chars else 0
    st["semicolons_per_1k"] = round(prose.count("；") / chars * 1000, 1) if chars else 0
    st["bold_per_1k"] = round(prose.count("**") / 2 / chars * 1000, 1) if chars else 0
    R["stats"][name] = st

    def err(msg): R["errors"].append(f"{name}: {msg}")
    def warn(msg): R["warns"].append(f"{name}: {msg}")

    # 文风
    if name.startswith("ch") and chars > 3000:
        if st["avg_sentence"] < TH["avg_sentence_min"]:
            warn(f"平均句长 {st['avg_sentence']} 字，低于 {TH['avg_sentence_min']}：可能是碎句或清单体")
        if st["avg_sentence"] > TH["avg_sentence_max"]:
            warn(f"平均句长 {st['avg_sentence']} 字，高于 {TH['avg_sentence_max']}")
        if st["over_100"] > TH["over_100_max"]:
            warn(f"超过 100 字的句子 {st['over_100']} 句（上限 {TH['over_100_max']}）")
        if st["over_150"] > TH["over_150_max"]:
            err(f"超过 150 字的句子 {st['over_150']} 句")
        if st["list_share"] > TH["list_share_max"]:
            warn(f"列表字数占正文 {st['list_share']:.0%}（上限 {TH['list_share_max']:.0%}）：读起来像技术文档")
        if st["short_para_share"] > TH["short_para_share_max"]:
            warn(f"单句段落占 {st['short_para_share']:.0%}（上限 {TH['short_para_share_max']:.0%}）：段落过碎")
        if st["para_avg"] < TH["para_avg_min"]:
            warn(f"散文段落平均 {st['para_avg']} 字（下限 {TH['para_avg_min']}）：论证没有展开")
        if st["tables_per_10k"] > TH["tables_per_10k_max"]:
            warn(f"每万字 {st['tables_per_10k']} 张表（上限 {TH['tables_per_10k_max']}）")
        if st["semicolons_per_1k"] > TH["semicolons_per_1k_max"]:
            err(f"每千字分号 {st['semicolons_per_1k']} 个（上限 {TH['semicolons_per_1k_max']}）：分号不能代替句号或逗号")
        if st["bold_per_1k"] > TH["bold_per_1k_max"]:
            warn(f"每千字加粗 {st['bold_per_1k']} 处（上限 {TH['bold_per_1k_max']}）")
        if st["tags_per_1k"] > TH["tags_per_1k_max"]:
            warn(f"每千字证据标签 {st['tags_per_1k']} 个（上限 {TH['tags_per_1k_max']}）")
        for s in sorted(sents, key=len, reverse=True)[:3]:
            if len(s) > 100:
                R["long"].append(f"{name} ({len(s)} 字): {s[:90]}…")

    # 标题
    for k, h in bl:
        if k == "heading":
            title = re.sub(r"^#+\s*(第\s*\d+\s*[章篇]|[\d.]+|附录\s*\w)?\s*", "", h)
            if cjk_len(title) > TH["heading_max_chars"]:
                warn(f"标题过长（{cjk_len(title)} 字）：{h}")

    # 残留、术语、事实
    for label, pat in ARTIFACTS.items():
        n = len(re.findall(pat, body_nc))
        if label in REFS_ARTIFACTS:  # 参考资料一节也要检查（第 1 轮 ch07 的假名就在参考资料里）
            n += len(re.findall(pat, refs))
        if n:
            err(f"残留「{label}」{n} 处")
    for label, pat in FORMAT_WARNS.items():
        n = len(re.findall(pat, body_nc))
        if n:
            warn(f"{label}：{n} 处")
    for term in BANNED_TERMS:
        pat = rf"(?<![A-Za-z_]){re.escape(term)}(?![A-Za-z_])"
        n = len(re.findall(pat, body))
        if n:
            err(f"基线废弃写法 `{term}` {n} 处")
    for label, pat in BANNED_REGEX.items():
        n = len(re.findall(pat, body))
        if n:
            err(f"{label}：{n} 处")
    body_d = norm_dates(body + "\n" + refs)  # 事实检查包含参考资料
    for table, report in ((FACT_ERRORS, err), (FACT_WARNS, warn)):
        for label, spec in table.items():
            pat, excl = spec if isinstance(spec, tuple) else (spec, None)
            for m in re.finditer(pat, body_d):
                a = max(0, m.start() - 25)
                if excl and re.search(excl, body_d[max(0, m.start() - 30): m.end() + 30]):
                    continue
                report(f"事实：{label} …{body_d[a:m.end() + 15].strip()}…")

    # 证据标签写法
    no_inline = re.sub(r"`[^`\n]*`", "", body_nc)
    for label, pat in TAG_VARIANTS.items():
        n = len(re.findall(pat, no_inline))
        if n:
            err(f"证据标签写法不合规「{label}」{n} 处")
    reuse = [m.group(0) for m in re.finditer(TAG_LETTER_REUSE, no_inline)
             if not re.search(TAG_META_CONTEXT, no_inline[max(0, m.start() - 30): m.end() + 10])]
    if reuse:
        err(f"证据标签字母被用作其他编号 {len(reuse)} 处（{', '.join(sorted(set(reuse)))}），门禁、模式等请换用其他前缀")
    trad = sorted({c for c in body_nc if c in TRADITIONAL_CHARS})
    if trad:
        warn(f"疑似繁体残字：{''.join(trad)}")

    # 代码块
    for m in re.finditer(r"^```([^\n]*)\n(.*?)^```", body, flags=re.S | re.M):
        lang, code = m.group(1).strip().lower(), m.group(2)
        head = code.lstrip()[:200]
        if lang == "mermaid" or "%%{init" in code or re.match(r"(?:flowchart|graph|sequenceDiagram|stateDiagram)\b", head):
            err("正文中有 Mermaid 源码，应放在 figures/src/，正文只引用 SVG")
            continue
        lines = [l.strip() for l in code.split("\n") if l.strip()]
        if not lang:
            warn(f"代码块没有标注语言：{head[:40]!r}")
        elif lang == "sql" and not re.search(r"\b(?:SELECT|WITH|CREATE|INSERT|MERGE|UPDATE|DELETE|config)\b", code, re.I):
            warn(f"代码块标为 sql，但内容不像 SQL：{head[:40]!r}")
        # 导出时被拆成"一词一行"的代码：大部分行只有一个不含空格的短词元
        if len(lines) >= 8:
            frag = sum(1 for l in lines if " " not in l and len(l) <= 25 and l not in ("{", "}", "},", "[", "]", "],", ");", ")"))
            if frag / len(lines) > 0.5:
                err(f"代码块疑似被拆成一词一行（{frag}/{len(lines)} 行）：{head[:40]!r}")

    # 重复段落（去掉列表编号后完全相同）
    seen = {}
    for k, b in bl:
        if k not in ("para", "list"):
            continue
        for piece in (b.split("\n") if k == "list" else [b]):
            key = re.sub(r"\s", "", re.sub(r"^\s*(?:[-*+]|\d+[.、)])\s*", "", piece))
            if len(key) < 60:
                continue
            if key in seen:
                err(f"整段重复：{key[:40]}…")
            seen[key] = name
            R["paras"].setdefault(key, set()).add(name)

    # 有序列表编号应从 1 连续递增
    for k, b in bl:
        if k == "list":
            nums = [int(x) for x in re.findall(r"^\s*(\d+)[.、)]\s", b, flags=re.M)]
            if len(nums) >= 2 and nums != list(range(nums[0], nums[0] + len(nums))):
                warn(f"有序列表编号不连续：{nums[:8]}")

    # 交叉引用与定义（全书汇总后在 main 中检查）
    for h in (b for k, b in bl if k == "heading"):
        mm = re.match(r"^#+\s*(\d+(?:\.\d+)+)\s", h)
        if mm:
            R["sections"].add(mm.group(1))
    captions = Counter()
    for mm in re.finditer(r"^\s*\*\*(表|图)\s*(\d+-\d+[A-Z]?)\s*[｜|：:]", body, flags=re.M):
        captions[mm.group(1) + mm.group(2)] += 1
    for mm in re.finditer(r"^\s*(?:\*\*|\*)?(表|图)\s*(\d+-\d+[A-Z]?)\s*[｜|：:]", body, flags=re.M):
        R["defs"].add(mm.group(1) + mm.group(2))
    for obj, n in captions.items():
        if n > 1:
            err(f"{obj} 的标题出现 {n} 次，编号重复")
    for mm in re.finditer(r"!\[\s*(图)\s*(\d+-\d+)", body):
        R["defs"].add(mm.group(1) + mm.group(2))
    for mm in re.finditer(r"(?<![\d.])(\d{1,2}(?:\.\d{1,2}){1,2})\s*节", no_inline):
        R["sec_refs"].append((name, mm.group(1)))
    for mm in re.finditer(r"(表|图)\s*(\d+-\d+[A-Z]?)", no_inline):
        R["obj_refs"].append((name, mm.group(1) + mm.group(2)))
    for mm in re.finditer(r"第\s*(\d+)\s*章", no_inline):
        if not 1 <= int(mm.group(1)) <= 15:
            err(f"引用了不存在的第 {mm.group(1)} 章")
    for d in re.findall(r"DA-0\d\d", body_nc):
        R["da_refs"].append((name, d))

    # 单一归属
    if name.startswith("ch"):
        for label, (pat, owner) in OWNERSHIP.items():
            n = len(re.findall(pat, body_nc))
            if name != owner and n > OWNERSHIP_MAX_ELSEWHERE:
                warn(f"单一归属：「{label}」归属 {owner}，本章出现 {n} 次（上限 {OWNERSHIP_MAX_ELSEWHERE}）")
    n_abs = len(re.findall(ABSOLUTE_WORDS, body_nc))
    if n_abs > TH["absolute_words_max"]:
        warn(f"绝对化用词 {n_abs} 处（上限 {TH['absolute_words_max']}）")

    # 引用
    if name.startswith("ch"):
        cited = set(CITE_RE.findall(body_nc))
        listed = {}
        for line in refs.split("\n"):
            m = re.match(r"\s*(?:\[|［)?(\d{1,3})(?:\]|］|\.|、)\s*(.*)", line)
            if m:
                listed[m.group(1)] = m.group(2)
        if not refs:
            err("没有参考资料一节")
        for c in sorted(cited - set(listed), key=int):
            err(f"正文引用［{c}］在参考资料中不存在")
        for c in sorted(set(listed) - cited, key=int):
            warn(f"参考资料 {c} 未在正文引用")
        for c, entry in listed.items():
            if "http" not in entry:
                err(f"参考资料 {c} 没有 URL")
        if not cited and st["tags"]:
            err("有证据标签但没有任何行内引用编号")

    # 图
    for m in re.finditer(r"\]\((\.\./figures/[^)]+)\)", body):
        R["figrefs"].append((name, m.group(1)))
    return body


def check_claims(claims_path: Path, book_text: str, R):
    rows = list(csv.DictReader(claims_path.open(encoding="utf-8-sig"), delimiter="\t"))
    flat = re.sub(r"\s", "", book_text)
    status = Counter()
    for r in rows:
        st = (r.get("r2_status") or "").strip()
        status[st.split("(")[0] or "（空）"] += 1
        if not st:
            R["errors"].append(f"claims: {r['claim_id']} 没有填写 r2_status")
            continue
        if st.startswith(("MERGED", "DROPPED_DUP")) and not (r.get("r2_location") or "").strip():
            R["errors"].append(f"claims: {r['claim_id']} 为 {st}，但没有写明归属位置")
        if st in ("KEPT", "MOVED", "CORRECTED"):
            toks = set(re.findall(r"[A-Za-z][A-Za-z0-9]*(?:[_.:/][A-Za-z0-9]+)+|[A-Z][a-z]+[A-Z]\w+|\d[\d,]{2,}\d", r["text"]))
            toks = {t.replace(",", "") if t[0].isdigit() else t for t in toks}
            if len(toks) >= 2:
                miss = [t for t in toks if t not in flat and t.replace(",", "") not in flat]
                if len(miss) / len(toks) > 0.5:
                    R["warns"].append(f"claims: {r['claim_id']}（{st}）的关键标识在新稿中缺失过半：{', '.join(sorted(miss)[:6])}")
    if rows and status.get("KEPT", 0) + status.get("kept", 0) == len(rows):
        R["errors"].append("claims: 全部论断都标为 KEPT，与去重和迁移要求不符，台账未真正填写")
    lower = [k for k in status if k and k != k.upper() and k != "（空）"]
    if lower:
        R["errors"].append(f"claims: r2_status 取值不合规（应为大写）：{', '.join(lower)}")
    R["info"].append("论断去向：" + "，".join(f"{k} {v}" for k, v in status.most_common()))


def main():
    ap = argparse.ArgumentParser()
    root = Path(__file__).resolve().parents[1]
    ap.add_argument("--book", default=str(root / "book"))
    ap.add_argument("--claims", default=None)
    ap.add_argument("--out", default=None)
    a = ap.parse_args()
    book = Path(a.book)
    R = {"errors": [], "warns": [], "info": [], "stats": {}, "long": [], "figrefs": [],
         "paras": {}, "sections": set(), "defs": set(), "sec_refs": [], "obj_refs": [], "da_refs": []}

    files = sorted((book / "chapters").glob("ch*.md"))
    extra = [book / "front-matter.md", *sorted((book / "parts").glob("*.md")),
             *sorted((book / "appendices").glob("*.md"))]
    all_body = []
    for p in [*extra, *files]:
        if p.exists():
            all_body.append(check_chapter(p.stem, p.read_text(encoding="utf-8"), R))
    book_text = "\n".join(all_body)

    for ch, ref in R["figrefs"]:
        if not (book / "chapters" / ref).resolve().exists():
            R["errors"].append(f"{ch}: 图文件不存在 {ref}")

    # 跨章整段重复
    for key, names in R["paras"].items():
        if len(names) > 1:
            R["errors"].append(f"跨章整段重复（{', '.join(sorted(names))}）：{key[:40]}…")

    # 交叉引用：节号、表号、图号必须存在
    for ch, sec in sorted(set(R["sec_refs"])):
        if sec not in R["sections"]:
            R["errors"].append(f"{ch}: 引用的 {sec} 节不存在")
    for ch, obj in sorted(set(R["obj_refs"])):
        if obj not in R["defs"]:
            R["errors"].append(f"{ch}: 引用的{obj}不存在（没有找到对应的图题或表题）")

    # DA 实验编号：必须是事实台账里已有的编号；有附录 A 时必须在附录 A 中列出
    known = set()
    for d in (root / "ledger", root / "facts"):
        for f in (d.glob("*") if d.is_dir() else []):
            if f.is_file():
                known |= set(re.findall(r"DA-0\d\d", f.read_text(encoding="utf-8", errors="ignore")))
    appendix = book / "appendices" / "appendix-a-experiments.md"
    listed = set(re.findall(r"DA-0\d\d", appendix.read_text(encoding="utf-8"))) if appendix.exists() else None
    for ch, da in sorted(set(R["da_refs"])):
        if known and da not in known:
            R["errors"].append(f"{ch}: 实验编号 {da} 不在事实台账中，疑似编造")
        if listed is not None and ch != appendix.stem and da not in listed:
            R["errors"].append(f"{ch}: 实验编号 {da} 没有列入附录 A")

    # 全书必须出现的已核实事实
    flat_book = norm_dates(book_text)
    for label, pat in REQUIRED_FACTS.items():
        if not re.search(pat, flat_book):
            R["errors"].append(f"全书: 缺少已核实事实「{label}」")

    total = sum(s["chars_with_tables"] for n, s in R["stats"].items() if n.startswith("ch"))
    R["info"].append(f"各章正文与表格合计 {total:,} 字（目标 {TH['book_chars_min']:,}–{TH['book_chars_max']:,}）")
    if not TH["book_chars_min"] <= total <= TH["book_chars_max"]:
        R["warns"].append(f"全书: 正文 {total:,} 字，不在目标区间")

    if a.claims:
        check_claims(Path(a.claims), book_text, R)

    L = ["# R2 自检报告", ""]
    L += [f"- ERROR {len(R['errors'])}，WARN {len(R['warns'])}", ""]
    L += ["## 统计", "", "| 文件 | 字数 | 平均句长 | >100字 | 列表占比 | 单句段占比 | 段均字数 | 表/万字 | 标签/千字 |",
          "| :--- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |"]
    for n, s in R["stats"].items():
        L.append(f"| {n} | {s['chars']:,} | {s['avg_sentence']} | {s['over_100']} | {s['list_share']:.0%} | "
                 f"{s['short_para_share']:.0%} | {s['para_avg']} | {s['tables_per_10k']} | {s['tags_per_1k']} |")
    for title, key in (("INFO", "info"), ("ERROR", "errors"), ("WARN", "warns"), ("最长句（每章前 3）", "long")):
        L += ["", f"## {title}", ""] + [f"- {x}" for x in R[key]]
    report = "\n".join(L) + "\n"
    if a.out:
        Path(a.out).write_text(report, encoding="utf-8")
    sys.stdout.write(report)
    return 1 if R["errors"] else 0


if __name__ == "__main__":
    sys.exit(main())
