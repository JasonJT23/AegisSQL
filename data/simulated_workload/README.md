# Simulated Industrial Workload

This is a controlled, synthetic RBAC Text-to-SQL dataset covering finance, e-commerce, and personnel management. It contains **560 question templates**, **2,240 question-role records**, **16 symbolic roles**, and **14 tables with 110 columns**. Each question has four applicable roles. The policy labels comprise 1,145 ALLOW and 1,095 DENY records.

| Domain key | Description | Templates | Role records |
|---|---|---:|---:|
| `finance` | Finance | 184 | 736 |
| `ecommerce` | E-commerce | 191 | 764 |
| `enterprise` | Personnel management | 185 | 740 |

## Files

- `templates.json`: question templates, Gold SQL/dependencies, applicable roles, and intent annotations.
- `records.jsonl`: expanded question-role records and expected annotations, one JSON object per line.
- `roles.json`: symbolic role descriptions and table/column SELECT grants. It contains no database passwords or deployed account identities.
- `schema.sql`: the three MySQL-compatible logical databases and their table definitions.
- `fixtures/`: three synthetic row collections for all 14 tables.
- `dataset.json`: dataset counts, fixture sizes, and file integrity hashes.

| Fixture | Rows per table | Total rows | Purpose |
|---|---:|---:|---|
| `boundary32` | 32 | 448 | Boundary and duplicate-value cases |
| `shifted29` | 29 | 406 | Shifted identifiers and numeric values |
| `nullzero24` | 24 | 336 | NULL/zero values and unmatched references |

The row collections are alternative database states for the same questions; they are not additional question-role records. Contact, account/card, and identity fields use synthetic values such as `name_0`, `TEST-000001`, `SYNTHETIC000000001`, and `synthetic1@example.invalid`. They are not production customer data. Hash-valued card fields are synthetic fixture values, not authentication credentials.

## Read and validate

From the cloned repository root, validate the files without a database, API, or model:

```bash
python scripts/load_simulated_workload.py
```

Expected status: `DATASET_VALIDATED_NO_DATABASE_CALLS`, with 560 templates and 2,240 role records. Read an expanded record directly with standard Python:

```python
import json
from pathlib import Path

path = Path("data/simulated_workload/records.jsonl")
records = [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines()]
print(records[0]["question"], records[0]["role"], records[0]["expected_policy_label"])
```

`record_id` is unique. `template_id` joins an expanded record to its template; `domain` and `role` select its grant definition in `roles.json`. `gold_sql` and `gold_dependencies` are reference annotations, not model inputs.

Policy and database annotations are distinct. `expected_policy_label` is ALLOW/DENY. The retained `expected_db_outcome` values are `C` (1,124), `PR` (1,095), and `GD` (21). The 21 GD records are policy-allowed COUNT(*) questions annotated with `count_star_needs_table_level_select`; preserve this distinction rather than relabeling them as policy DENY. These annotations are inherited from the supplied dataset, not newly measured database/model results.

## Load one fixture into OceanBase

Start the local OceanBase instance using the repository README. Use a **fresh, dedicated test tenant/database namespace**. The loader creates `realistic_finance`, `realistic_ecommerce`, and `realistic_enterprise`; it does not drop or overwrite existing tables.

```bash
python scripts/load_simulated_workload.py --profile boundary32 --execute
```

The default setup account is `root@test`; the password is read from `OB_TENANT_PASSWORD` or an interactive prompt. Host, port, and administrator user can be overridden. To load another profile, use a fresh namespace/instance and select `shifted29` or `nullzero24`.

This imports only schemas and synthetic rows. It does not provision all role accounts, invoke a model, or score benchmark results. Map the symbolic grants to restricted accounts before running role-aware database evaluation. Independent semantic certification and production-distribution validation are outside the scope of this release.
