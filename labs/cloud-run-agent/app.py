"""Minimal data-agent service: NL -> Gemini SQL -> deterministic guard -> BigQuery.

Stdlib only. Runs on Cloud Run with a least-privilege service account:
- roles/aiplatform.user (call Gemini on Vertex/Gemini platform)
- roles/bigquery.jobUser (run query jobs)
- dataset-level READER on data_agent_lab only
"""
import json
import os
import re
import urllib.request
from http.server import BaseHTTPRequestHandler, HTTPServer

PROJECT = os.environ["PROJECT_ID"]
MODEL = os.environ.get("MODEL", "gemini-3.8-flash")
TABLE = "data_agent_lab.orders"
SCHEMA = "order_id INT64, region STRING, amount FLOAT64, order_date DATE, status STRING"
METRIC = "revenue 只统计 status='completed' 的 amount 合计"
FORBIDDEN = re.compile(
    r"\b(INSERT|UPDATE|DELETE|DROP|CREATE|ALTER|TRUNCATE|MERGE|GRANT|REVOKE|EXPORT|CALL)\b",
    re.I,
)


def access_token():
    req = urllib.request.Request(
        "http://metadata.google.internal/computeMetadata/v1/instance/service-accounts/default/token",
        headers={"Metadata-Flavor": "Google"},
    )
    with urllib.request.urlopen(req, timeout=10) as r:
        return json.load(r)["access_token"]


def post_json(url, payload, token):
    req = urllib.request.Request(
        url,
        data=json.dumps(payload).encode(),
        headers={"Authorization": f"Bearer {token}", "Content-Type": "application/json"},
        method="POST",
    )
    with urllib.request.urlopen(req, timeout=50) as r:
        return json.load(r)


def generate_sql(question, token):
    prompt = (
        f"你是 NL2SQL 翻译器。表 {TABLE} 字段：{SCHEMA}。"
        f"指标定义：{METRIC}。问题：{question}。只输出一条 BigQuery SQL，不要解释。"
    )
    url = (
        f"https://aiplatform.googleapis.com/v1/projects/{PROJECT}/locations/global"
        f"/publishers/google/models/{MODEL}:generateContent"
    )
    resp = post_json(
        url,
        {
            "contents": [{"role": "user", "parts": [{"text": prompt}]}],
            "generationConfig": {"temperature": 0, "maxOutputTokens": 512},
        },
        token,
    )
    return resp["candidates"][0]["content"]["parts"][0]["text"]


def guard(sql):
    """Deterministic control plane: whitelist + single SELECT + cost cap downstream."""
    s = sql.strip().strip("`").strip()
    s = re.sub(r"^sql\s*", "", s, flags=re.I).strip().rstrip(";").strip()
    if ";" in s:
        raise ValueError("multiple statements rejected")
    if not re.match(r"(?is)^SELECT\b", s):
        raise ValueError("only SELECT allowed")
    if TABLE not in s:
        raise ValueError(f"only table {TABLE} allowed")
    if FORBIDDEN.search(s):
        raise ValueError("forbidden keyword rejected")
    if not re.search(r"(?i)\bLIMIT\b", s):
        s += " LIMIT 100"
    return s


def run_bigquery(sql, token):
    url = f"https://bigquery.googleapis.com/bigquery/v2/projects/{PROJECT}/queries"
    resp = post_json(
        url,
        {
            "query": sql,
            "useLegacySql": False,
            "location": "US",
            "maximumBytesBilled": "100000000",  # 100 MB hard cap
            "timeoutMs": 30000,
        },
        token,
    )
    fields = [f["name"] for f in resp.get("schema", {}).get("fields", [])]
    rows = [
        {fields[i]: cell.get("v") for i, cell in enumerate(row["f"])}
        for row in resp.get("rows", [])
    ]
    return rows, resp.get("totalBytesProcessed")


class Handler(BaseHTTPRequestHandler):
    def _send(self, code, obj):
        body = json.dumps(obj, ensure_ascii=False).encode()
        self.send_response(code)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        self._send(200, {"ok": True, "service": "data-agent-lab", "model": MODEL, "table": TABLE})

    def do_POST(self):
        try:
            length = int(self.headers.get("Content-Length", 0))
            question = json.loads(self.rfile.read(length) or b"{}").get("question", "")
            if not question:
                return self._send(400, {"error": "question required"})
            token = access_token()
            raw_sql = generate_sql(question, token)
            sql = guard(raw_sql)
            rows, bytes_processed = run_bigquery(sql, token)
            self._send(200, {"question": question, "sql": sql, "rows": rows,
                             "bytes_processed": bytes_processed})
        except ValueError as e:
            self._send(422, {"error": f"guard rejected: {e}"})
        except Exception as e:  # surface real upstream errors, never fake results
            self._send(502, {"error": f"{type(e).__name__}: {e}"})

    def log_message(self, *args):
        pass


if __name__ == "__main__":
    HTTPServer(("0.0.0.0", int(os.environ.get("PORT", "8080"))), Handler).serve_forever()
