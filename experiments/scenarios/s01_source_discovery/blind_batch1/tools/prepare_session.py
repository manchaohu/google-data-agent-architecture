#!/usr/bin/env python3
"""准备一次真实会话：复制 kit 到独立工作目录，渲染提示词，记录 kit 摘要和开始时间。

  python3 prepare_session.py --kit KITDIR --run-id R3 --group A|B --work /tmp/sessions/R3 \
      [--confirmed-file confirmed.txt] [--deps /path/to/duckdb/site]
工作目录名、run_id 都不含组别。组别只写进 session_record.json（验收方看不到）。
"""
import argparse, hashlib, json, os, shutil, sys, time

HERE = os.path.dirname(os.path.abspath(__file__))
BATCH = os.path.dirname(HERE)


def digest_dir(path):
    h = {}
    for dp, _, fs in os.walk(path):
        for f in sorted(fs):
            p = os.path.join(dp, f)
            if "__pycache__" in p:
                continue
            h[os.path.relpath(p, path)] = hashlib.sha256(open(p, "rb").read()).hexdigest()
    return dict(sorted(h.items()))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--kit", required=True); ap.add_argument("--run-id", required=True)
    ap.add_argument("--group", required=True, choices=["A", "B", "PILOT"]); ap.add_argument("--work", required=True)
    ap.add_argument("--confirmed-file", default=None); ap.add_argument("--deps", default="/projects/sandbox/.pydeps")
    ap.add_argument("--dataset", default="unknown")
    a = ap.parse_args()
    if os.path.exists(a.work):
        sys.exit(f"工作目录已存在，每次会话必须用新目录：{a.work}")
    shutil.copytree(a.kit, a.work)
    kit_digest = digest_dir(a.kit)  # kit 摘要只含验收方提供的文件，补充说明单独记录
    shutil.copy(os.path.join(BATCH, "PACKAGE_SCHEMA_V2_COMPLETE.md"), a.work)  # 对所有正式会话统一追加
    confirmed = ("业务方已确认（本次任务的共同输入）：\n" + open(a.confirmed_file, encoding="utf-8").read().strip()
                 if a.confirmed_file else "业务方没有提供额外的已确认事项。")
    method = open(os.path.join(BATCH, "method_B.md" if a.group == "B" else "method_A.md"), encoding="utf-8").read().strip()
    prompt = (open(os.path.join(BATCH, "prompt_template.md"), encoding="utf-8").read()
              .replace("{WORKDIR}", os.path.abspath(a.work)).replace("{DEPS}", a.deps).replace("{RUN_ID}", a.run_id)
              .replace("{CONFIRMED_BLOCK}", confirmed).replace("{METHOD_BLOCK}", method))
    meta = os.path.join(a.work + ".meta")  # 放在工作目录之外，Agent 看不到
    os.makedirs(meta)
    open(os.path.join(meta, "prompt.md"), "w", encoding="utf-8").write(prompt)
    rec = {"run_id": a.run_id, "group": a.group, "dataset": a.dataset, "work_dir": os.path.abspath(a.work),
           "kit_dir": os.path.abspath(a.kit), "kit_sha256": hashlib.sha256(json.dumps(kit_digest, sort_keys=True).encode()).hexdigest(),
           "kit_files": kit_digest, "supplement_sha256": hashlib.sha256(open(os.path.join(BATCH, "PACKAGE_SCHEMA_V2_COMPLETE.md"), "rb").read()).hexdigest(), "prompt_sha256": hashlib.sha256(prompt.encode()).hexdigest(),
           "confirmed_block": confirmed, "prepared_at_utc": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
           "prepared_epoch": time.time()}
    json.dump(rec, open(os.path.join(meta, "prepared.json"), "w", encoding="utf-8"), ensure_ascii=False, indent=2)
    print(json.dumps({"prompt": os.path.join(meta, "prompt.md"), "kit_sha256": rec["kit_sha256"], "work": a.work}, ensure_ascii=False))


if __name__ == "__main__":
    main()
