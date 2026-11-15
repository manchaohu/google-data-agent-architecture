附件 google-data-agent-r2-round2.zip 包含对你上一轮交付（r2-output）的审查报告 REVIEW.md、修正后的自检脚本 tools/check_r2.py，以及事实底稿 facts/。

请在你上一轮的稿子上返工，不要从头重写。上一轮的段落体文风是对的，要保留。需要解决的问题都在 REVIEW.md 第 2 节，按优先级排列如下：

1. DAK 事实（2.1）：ch02 2.4、ch07、ch08、ch11 中关于 DAK 的仓库、版本、安装方式、MCP 服务器、Skills 的描述，全部按 facts/dak_fact_sheet.md 重写。
   - 仓库是 GoogleCloudPlatform/data-agent-kit-plugin，1.3.0 发布于 2026-11-11；
   - 共 15 个 MCP 服务器，41 个 Skills。
   删除"data-agent-kit 仓库 v1.3.0、2026-04-07、提交 dc569bb、gemini-extension.json、5 类连接器、genai-toolbox --prebuilt"等无法核实的内容。
2. 其他事实（2.2）：按表中"应为"一列逐条修改。facts/key_facts.md 之外的新事实，没有官方 URL 的一律删除或标为［U］。NEW_FACTS.md 按 key_facts.md 的原编号 F01–F16 重写。
3. 句子（2.3）：
   - 分号只用于真正并列的分句，每千字不超过 4 个；
   - 用句号断开过长的句子，平均句长按句号统计应在 40–60 字，不出现超过 150 字的句子；
   - 把多余的加粗去掉。
   拆句时保持段落体：拆的是句子，不是段落，不要退回列表。
4. 重复与台账（2.4）：按 ANALYSIS.md 第 2.1 节的单一归属表删除跨章重复。如实填写 claims_r2.tsv，r2_status 用大写的 KEPT / MOVED / MERGED(id) / DROPPED_DUP / CORRECTED，并写明位置。
5. 其他（2.5）：删除日文假名；更新 CHANGELOG_R2.md 中的统计，以脚本输出为准。

完成后运行 python tools/check_r2.py --book <输出>/book --claims <输出>/claims_r2.tsv --out <输出>/CHECK_REPORT.md，直到 ERROR 为 0。不要为了通过检查而调整标点或格式；指标只是帮助发现问题，判断标准仍是 STYLE.md。

交付物与上一轮相同，打包为 r2-output-round2.zip。另外附一份 ROUND2_FIXES.md，逐条对应 REVIEW.md 第 2 节说明修改了什么、在哪里。
