# Optional real OceanBase example

The default demo is SQLite. It demonstrates the same separation between a predicted dependency gate and native database authorization, but it is not an OceanBase benchmark result.

For OceanBase, install the optional dependencies, use a dedicated MySQL-compatible test tenant/database, and review the templates in `examples/oceanbase/`. No setup SQL is run by installation, import, demo, validation or CI.

1. An authorized database owner creates the tiny staff table and restricted reader/HR accounts. Replace password placeholders; do not commit filled credentials. Check the DDL against the deployed OceanBase version.
2. Set AEGISSQL_OB_USER and AEGISSQL_OB_PASSWORD for the selected restricted account. Do not configure root/admin. Set AEGISSQL_API_KEY separately.
3. Configure `configs/infer.oceanbase.json` with that tenant's host/database, SQL model/provider and local model locations.
4. Run `python scripts/infer.py --config configs/infer.oceanbase.json --input examples/request.json --execute-live` after preparing the real PIDG model.

The initial PIDG call and up to three SCDG recovery calls use only the question/schema/Evidence. SQL is generated after SCDG ALLOW and executed with the configured restricted credentials. Native authorization remains active. A permission error1142/1143 can trigger the existing one-time COUNT(*)→COUNT(column) rewrite using the same account; no extra SQL API request is made. This legacy rewrite is NULL-sensitive and not a semantic equivalence guarantee or paper contribution.

Request policy is a trusted, operator-provided experiment configuration, not an end-user permission claim. In a deployed service bind authenticated identity to server-owned policies and actual database grants. This small CLI is not a public multi-user authentication server and does not derive all role mappings automatically. HR and reader requests must use their corresponding real restricted database accounts.

No administrator fallback executes predicted SQL. Connection/service failures are surfaced, not converted to successful denials. The real OceanBase/API/model paths were not run during this repository preparation. Paper efficiency reproduction also requires the original vLLM/service deployment, warmup and measurement conditions; these examples do not reproduce old latency numerically.
