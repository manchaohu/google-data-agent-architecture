#!/usr/bin/env python3
"""生成正式矩阵的随机化分配：2 套数据 × A/B × 重复 2 次 = 8 次会话。

公开文件 assignment_public.json：盲化编号、执行顺序、对分配的承诺摘要（sha256(salt + 分配)），不含组别。
封存文件（放在仓库之外）：组别分配和 salt。结果评分锁定后，用 summarize.py 校验承诺并揭示组别。
  python3 make_assignment.py --seed 20261126 --sealed /projects/sandbox/.sessions/assignment_sealed.json --public assignment_public.json
"""
import argparse, hashlib, json, os, random, secrets

ap = argparse.ArgumentParser()
ap.add_argument("--seed", type=int, required=True); ap.add_argument("--sealed", required=True); ap.add_argument("--public", required=True)
a = ap.parse_args()
if os.path.exists(a.sealed) or os.path.exists(a.public):
    raise SystemExit("分配已存在，不允许覆盖（覆盖会破坏承诺）")
rng = random.Random(a.seed)
mapping = {}
for ds in ("D1", "D2"):
    slots = ["A", "A", "B", "B"]
    rng.shuffle(slots)
    for k, g in enumerate(slots, 1):
        mapping[f"{ds}-S{k}"] = {"dataset": ds, "group": g}
order = list(mapping)
rng.shuffle(order)  # 两套数据、两组交错执行，避免漂移与组别混杂
salt = secrets.token_hex(16)
canon = json.dumps(mapping, sort_keys=True, ensure_ascii=False)
commit = hashlib.sha256((salt + canon).encode()).hexdigest()
os.makedirs(os.path.dirname(os.path.abspath(a.sealed)), exist_ok=True)
json.dump({"salt": salt, "mapping": mapping, "seed": a.seed}, open(a.sealed, "w", encoding="utf-8"), ensure_ascii=False, indent=2)
json.dump({"note": "盲化编号与执行顺序。组别分配已封存，承诺摘要 = sha256(salt + 分配的规范化 JSON)，揭示时由 summarize.py 校验。",
           "datasets": {"D1": "验收方的第 1 套未见数据（巧合唯一列）", "D2": "验收方的第 2 套未见数据（贷项税基已确认，业务线映射缺失）"},
           "run_ids": sorted(mapping), "exec_order": order, "commitment_sha256": commit,
           "per_cell": "每套数据 A 组 2 次、B 组 2 次", "seed": a.seed}, open(a.public, "w", encoding="utf-8"), ensure_ascii=False, indent=2)
print("exec_order:", order); print("commitment:", commit)
