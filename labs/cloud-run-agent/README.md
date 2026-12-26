# Cloud Run minimal data agent

NL -> Gemini (Vertex/Gemini platform, service-account ADC, no API key) -> deterministic guard
(single SELECT, table whitelist `data_agent_lab.orders`, forbidden DDL/DML, LIMIT 100,
maximumBytesBilled 100 MB) -> BigQuery -> JSON rows.

Deploy (private, scale to zero):

```bash
gcloud run deploy data-agent-lab --source . --region us-central1 \
  --service-account <runner-sa> --no-allow-unauthenticated \
  --min-instances 0 --max-instances 1 --cpu 1 --memory 512Mi --timeout 60 \
  --set-env-vars PROJECT_ID=<project>,MODEL=gemini-3.8-flash
```

Service account roles: `roles/aiplatform.user`, `roles/bigquery.jobUser`,
dataset-level READER on `data_agent_lab` only.
