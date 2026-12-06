# OceanBase local review setup

The industrial workflow runs generated SQL under a restricted OceanBase account. A local Docker instance avoids requiring an external database server for the first review run. The official image is intended for local testing, not production deployment.

## Start the database

Use Docker Compose on a host with at least two CPU cores and 8 GB RAM. Run from the repository root:

```bash
read -rsp "OceanBase tenant password: " OB_TENANT_PASSWORD
export OB_TENANT_PASSWORD
printf '\n'
docker compose -f configs/oceanbase.compose.yml up -d
docker compose -f configs/oceanbase.compose.yml logs -f
```

Wait for `boot success!`, then press Ctrl+C to leave the log viewer; the database keeps running. Initialization can take several minutes. The configuration binds SQL access to `127.0.0.1:2881` and uses the official `oceanbase/oceanbase-ce:latest` MINI image. This is a smoke-test environment; it does not pin the paper's historical server image.

## Initialize and verify restricted access

The setup helper requires PyMySQL, included in `requirements.txt`. The Docker test tenant uses `root@test` for setup. Read a new password for the demonstration reader:

```bash
read -rsp "Demo reader password: " AEGISSQL_OB_PASSWORD
export AEGISSQL_OB_PASSWORD
printf '\n'
python scripts/setup_oceanbase.py --initialize
export AEGISSQL_OB_USER='aegis_reader@test'
```

The helper creates `aegissql_demo.staff`, inserts three synthetic rows, creates `aegis_reader`, and grants SELECT only on `id`, `name`, and `department`. It connects as that reader and verifies both a permitted query and native denial of `salary`. Expected status: `OCEANBASE_DEMO_READY`, `allowed_query_rows: 3`, and `restricted_column_denied: true`. This database check does not require a model or SQL API.

Use a dedicated test instance. An existing reader account is not reset or granted new privileges automatically; if it already exists, use its known credentials and skip initialization. Setup never grants administrator privileges to the reader. It does not automatically create the optional HR account.

## Run AegisSQL

Install the base model and fine-tuned checkpoint, configure the SQL backend, and set `AEGISSQL_API_KEY` and `CUDA_VISIBLE_DEVICES` as described in the README. Then run:

```bash
python scripts/infer.py --config configs/infer.oceanbase.json --input examples/request.json --execute-live
```

For an existing OceanBase instance, supply `--host`, `--port`, and the tenant administrator's `--admin-user` to the setup helper, or provision a matching restricted account yourself. Change `executor.host`, `executor.port`, and `executor.database` in the inference configuration, and set `AEGISSQL_OB_USER` with the correct tenant suffix. The request policy must match the real account's grants.

## Execution behavior

PIDG and SCDG recovery use question/schema/evidence inputs. SQL generation starts only after SCDG ALLOW. OceanBase independently authorizes the SQL. A permission error 1142/1143 can trigger the existing COUNT rewrite under the same account, without another API call. It is NULL-sensitive and does not guarantee semantic equivalence.

The CLI consumes operator-owned policies; production integration must bind authenticated users to their actual restricted accounts. The local Docker/model/API path has not been executed in this preparation environment, which lacks Docker and CUDA; unit checks of setup control flow are separate from live OceanBase acceptance.

References: [official Docker deployment](https://github.com/oceanbase/docker-images/blob/main/oceanbase-ce/README.md), [OceanBase quick start](https://docs.oceanbase.com/oceanbase-database/quick-start-oceanbase-community-edition).
