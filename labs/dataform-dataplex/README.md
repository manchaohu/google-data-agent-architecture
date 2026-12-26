# Dataform + Dataplex experiment (P3, 2026-12-26)

## Dataform (verified)

- Repository `data-agent-lab` (us-central1, standalone), workspace `dev`,
  Dataform core 3.1.7, defaultDataset `data_agent_lab`, location US.
- Model `definitions/orders_revenue.sqlx`: table with assertions
  `uniqueKey: ["region"]`, `nonNull: ["revenue"]`; SQL is the completed-only
  revenue aggregation. Compile + run: 3/3 actions succeeded in 8s,
  assertions passed, output west 250 / east 200 / north 90.
- Negative assertion (`revenue > 1000` as assertion query returning rows
  where revenue <= 1000) failed as designed:
  "Assertion failed, expected zero rows." File kept in workspace; a full
  run will fail until it is removed — deliberate teaching artifact.
- IAM note: UI prompts to grant the Dataform service agent BigQuery roles;
  running with user credentials works without IAM changes.

## Dataplex / Knowledge Catalog (partially verified)

- Catalog auto-indexes new tables (orders_revenue + assertion tables
  appeared after the Dataform run). Entries show schema/system/timestamps;
  tags, description, contacts empty and editable; no owner field shown.
- Lineage: blocked behind enabling Data Lineage API, UI warns about
  billing impact. Not enabled in this round; lineage graph unverified.
- Data quality: scan `so-questions-2022-dq` created without lake/zone or
  payment prompt (3 rules: id null, id uniqueness, score range).
  Gotcha: user credentials only support one-time trigger.
  Run failed after ~20 min with platform "internal error", 0 records
  scanned, no pass rates. DQ result unverified; retry pending.
