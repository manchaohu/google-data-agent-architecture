#!/usr/bin/env bash
# 独立盲测演示：用验收方自己的数据源，走完 构建 → 探查 → 评分 → 回放 → 给真实 Agent 打包。
# 默认用仓库自带的演示数据源 src_c；验收方换成自己的文件即可：
#   WORLD=/path/src_x_world.json TRUTH=/path/src_x_truth.json SRC=src_x OUT=/tmp/blind bash blind_test_demo.sh
# 每一步打印命令和退出码；全部符合预期时脚本退出码为 0。
set -u
cd "$(dirname "$0")"
SRC="${SRC:-src_c}"
WORLD="${WORLD:-acceptance/cases/src_c_unseen_demo/world.json}"
TRUTH="${TRUTH:-acceptance/cases/src_c_unseen_demo/truth.json}"
OUT="${OUT:-/tmp/s01_blind}"
PY="${PYTHON:-python3}"
ENGINE="${ENGINE:-auto}"
rm -rf "$OUT"; mkdir -p "$OUT"
fail=0
step() {  # step <期望退出码> <说明> <命令...>
  local want="$1" label="$2"; shift 2
  echo; echo "\$ $*"
  "$@" > "$OUT/last.out" 2> "$OUT/last.err"; local rc=$?
  tail -n 4 "$OUT/last.out"; tail -n 2 "$OUT/last.err"
  if [ "$rc" -eq "$want" ]; then echo "[符合预期] $label：退出码 $rc"; else echo "[不符合预期] $label：退出码 $rc，期望 $want"; fail=1; fi
}
step 0 "构建只读数仓" $PY blind_cli.py build --world "$SRC=$WORLD" --out "$OUT/wh" --engine "$ENGINE"
step 0 "候选流程探查" $PY blind_cli.py run --strategy evidence_driven --warehouse-dir "$OUT/wh" --source "$SRC" --out "$OUT/det" --engine "$ENGINE"
step 0 "候选流程评分（要求所有轴通过）" $PY score_cli.py --package "$OUT/det/package.json" --probes "$OUT/det/probes.jsonl" \
     --truth "$TRUTH" --world "$SRC=$WORLD" --out "$OUT/det/report.json" --md "$OUT/det/report.md" --require-pass
step 0 "候选流程日志回放" $PY blind_cli.py replay --warehouse-dir "$OUT/wh" --source "$SRC" --probes "$OUT/det/probes.jsonl" --engine "$ENGINE"
step 0 "基线（规则扫描）探查" $PY blind_cli.py run --strategy rule_scan --warehouse-dir "$OUT/wh" --source "$SRC" --out "$OUT/base" --engine "$ENGINE"
step 1 "基线评分（负对照，应判失败）" $PY score_cli.py --package "$OUT/base/package.json" --probes "$OUT/base/probes.jsonl" \
     --truth "$TRUTH" --world "$SRC=$WORLD" --out "$OUT/base/report.json" --require-pass
step 0 "给真实 Agent 打包工作目录" $PY blind_cli.py kit --warehouse-dir "$OUT/wh" --source "$SRC" --out "$OUT/agent_kit" --engine "$ENGINE"
echo
echo "真实 Agent 盲测下一步：让 Agent 在 $OUT/agent_kit 里只通过 probe_cli.py 探查，写出 package.json，然后"
echo "  $PY score_cli.py --package <kit>/package.json --probes <kit>/probes.jsonl --truth \"$TRUTH\" --world \"$SRC=$WORLD\" --require-pass"
[ "$fail" -eq 0 ] && echo "盲测演示全部符合预期" || echo "盲测演示有步骤不符合预期"
exit "$fail"
