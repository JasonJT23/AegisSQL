# AegisSQL: Dependency-Aware Early Authorization for Text-to-SQL Services

**AegisSQL** adds early authorization to industrial Text-to-SQL services backed by **OceanBase**. It predicts the tables and columns required by a request, checks the user's read privileges before SQL generation, and sends allowed requests to the SQL backend. OceanBase independently authorizes the generated SQL under a restricted account.

The framework combines **Policy-Independent Dependency Grounding (PIDG)** with **Schema-Constrained Dependency Guard (SCDG)**. PIDG predicts dependencies from the question and full schema without role permissions as inputs; SCDG validates schema names, recovers unusable predictions, and checks privileges deterministically.

## Industrial Quick Start: OceanBase

Use a **local OceanBase container**, a **fine-tuned PIDG checkpoint**, and your SQL API. First verify database permissions without a model, then run the full request path.

```text
Question + full schema -> PIDG -> SCDG
                                  |
                        DENY -----+----- ALLOW
                          |               |
                    Return denial    Text-to-SQL API
                                          |
                             Restricted OceanBase account
                                          |
                            Native authorization + result
```

### 1. Install dependencies

Use Python 3.10 or later. Commands below use Bash on Linux. Real PIDG inference needs one CUDA GPU and a compatible PyTorch build; the paper used H800 80 GB GPUs. The OceanBase container needs Docker Compose, at least two CPU cores, and 8 GB RAM on the host.

```bash
git clone https://github.com/JasonJT23/AegisSQL.git
cd AegisSQL
python -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
python -m pip install -e .
```

### 2. Start OceanBase locally

Read a password locally; it is not written into the repository:

```bash
read -rsp "OceanBase tenant password: " OB_TENANT_PASSWORD
export OB_TENANT_PASSWORD
printf '\n'
docker compose -f configs/oceanbase.compose.yml up -d
docker compose -f configs/oceanbase.compose.yml logs -f
```

Wait for `boot success!`, then press Ctrl+C to leave the log viewer. The container keeps running. This official MINI test image binds the SQL port to `127.0.0.1:2881`; initialization can take several minutes. It is a local review environment, not a production deployment.

Create the staff table and a restricted reader, then verify native authorization:

```bash
read -rsp "Demo reader password: " AEGISSQL_OB_PASSWORD
export AEGISSQL_OB_PASSWORD
printf '\n'
python scripts/setup_oceanbase.py --initialize
export AEGISSQL_OB_USER='aegis_reader@test'
```

Expected output:

```json
{
  "status": "OCEANBASE_DEMO_READY",
  "allowed_query_rows": 3,
  "restricted_column_denied": true,
  "reader_user": "aegis_reader@test"
}
```

The setup helper uses the tenant administrator only for initialization. It then connects as the reader, verifies access to names/departments, and checks that reading salary is denied by OceanBase. An existing demo account is not silently reset. This step needs **neither model weights nor an API key**. For an existing OceanBase instance or a different tenant, see [database setup](docs/DATABASE.md).

### 3. Download the base and fine-tuned checkpoint

```bash
hf download Qwen/Qwen2.5-Coder-7B-Instruct --local-dir assets/Qwen2.5-Coder-7B-Instruct
python scripts/download_checkpoint.py --archive /path/to/pidg-finetuned.zip
```

**Checkpoint availability:** the fine-tuned ZIP is prepared, but its public release is pending. Until it is published, obtain `pidg-finetuned.zip` from the authors and use `--archive` above. The helper verifies archive/file SHA-256 values and installs it in `assets/pidg-finetuned/`, already selected by the inference configurations. The base model is also required.

The checkpoint is for **functional smoke tests**, not paper-measurement reproduction. See [model details](docs/PIDG_MODELS.md). Once the release is available, `python scripts/download_checkpoint.py` will download it automatically.

### 4. Configure the SQL API and run

Edit `configs/infer.oceanbase.json`:

| Field | Value |
|---|---|
| `pidg.base_model` | `../assets/Qwen2.5-Coder-7B-Instruct` |
| `pidg.adapter` | `../assets/pidg-finetuned` |
| `sql_api.base_url` | Your compatible API root, ending in `/v1` |
| `sql_api.model` | Your SQL-generation model ID |
| `executor.host` / `executor.port` | `127.0.0.1` / `2881` for the local container |
| `executor.database` | `aegissql_demo` |

Paths are relative to the configuration file. Keep the reader credentials exported above, then set the API key and select one GPU:

```bash
read -rsp "SQL API key: " AEGISSQL_API_KEY
export AEGISSQL_API_KEY
printf '\n'
export CUDA_VISIBLE_DEVICES=0
python scripts/infer.py --config configs/infer.oceanbase.json --input examples/request.json --execute-live
```

The request asks for employee names and departments under the reader policy. Inspect `pidg_source` (`LOCAL_PIDG_MODEL`), `dependencies`, `authorization`, `sql_calls`, and `status`. Correct permitted SQL returns `ANSWER` and three rows; SCDG rejection returns `POLICY_DENY` with zero SQL calls. OceanBase permission errors return `DB_AUTH_DENY`; unresolved dependencies return `DEPENDENCY_FAILURE`.

Database setup and full model inference are separate checks. This environment lacks Docker/CUDA; live steps are unexecuted here. The helper has mocked unit coverage.

## Datasets

RBAC downloads include questions, role policies, and labels:

| Dataset | Records | Permitted / denied | Download |
|---|---:|---:|---|
| Spider-RBAC | 6,926 | 3,683 / 3,243 | [JSON](https://huggingface.co/datasets/sharkiefff/RBAC-Text2SQL-Benchmark/resolve/main/spider/column_level_rbac_dataset_spider_v3_no_sm.json?download=true) |
| BIRD-RBAC | 10,175 | 3,596 / 6,579 | [JSON](https://huggingface.co/datasets/sharkiefff/RBAC-Text2SQL-Benchmark/resolve/main/bird/column_level_rbac_dataset_bird_v3_no_sm.json?download=true) |
| Simulated industrial workload | 2,240 | 1,145 / 1,095 | [Files](data/simulated_workload) / [ZIP](https://github.com/JasonJT23/AegisSQL/releases/download/simulated-workload-v1/simulated-workload-v1.zip) |

[Dataset card](https://huggingface.co/datasets/sharkiefff/RBAC-Text2SQL-Benchmark) · [Upstream code and evaluation harness](https://github.com/2020dfff/RBAC-Text2SQL-Benchmark). Obtain the corresponding database files from [Spider](https://github.com/taoyds/spider) and [BIRD](https://bird-bench.github.io/); the RBAC JSON files are not database backups.

Download the two RBAC JSON files from the repository root:

```bash
hf download sharkiefff/RBAC-Text2SQL-Benchmark --repo-type dataset --include 'spider/column_level_rbac_dataset_spider_v3_no_sm.json' 'bird/column_level_rbac_dataset_bird_v3_no_sm.json' --local-dir data/rbac
```

PIDG training has 2,458 examples in `data/pidg_train.jsonl`. The walkthrough uses a three-row database, not the full benchmark.

The simulated dataset includes 560 templates, symbolic grants, Gold SQL, schema, and three synthetic fixtures. Validate with `python scripts/load_simulated_workload.py`; add `--execute` to import one fixture into a fresh OceanBase test namespace. See its [dataset guide](data/simulated_workload/README.md).

## Repository Structure

```text
AegisSQL/
├── configs/              OceanBase Docker setup, inference, and training
├── data/                 PIDG training data and source metadata
├── docs/                 Database, model, training, and system guides
├── examples/             Request and SQL schema/account templates
├── models/               Checkpoint download URLs and checksums
├── scripts/
│   ├── setup_oceanbase.py    Create and verify the local restricted reader
│   ├── download_checkpoint.py  Install the fine-tuned checkpoint
│   ├── infer.py            Real PIDG, SQL API, and database request path
│   ├── demo.py             Offline examples without model or services
│   └── train_pidg.py       PIDG data validation and fine-tuning
├── src/aegissql/          PIDG, SCDG, SQL generation, and execution
├── tests/                Unit tests
├── requirements.txt      Runtime/training dependencies
└── pyproject.toml        Package metadata and optional dependencies
```

Weights are release assets installed under the ignored `assets/` directory.

## Optional: Offline Control-Flow Check

Without Docker, a GPU, or external services, run:

```bash
python scripts/demo.py
```

The five cases use fixed PIDG/SQL inputs and real SQLite native authorization. Expected statuses are `ANSWER`, `POLICY_DENY`, `ANSWER`, `POLICY_DENY`, and `DB_AUTH_DENY`, with SQL-call counts `1, 0, 1, 0, 1`. The final summary reports `model_inference: false`, `network_calls: 0`, and `passed: true`. This is not a model-quality or OceanBase test.

For real model inference against SQLite instead, keep the model and API configuration, then run `python scripts/infer.py --config configs/infer.sqlite.json --input examples/request.json --execute-live`.

## Optional: Train PIDG

After installing dependencies and downloading the base model:

```bash
python -m aegissql prepare-training --source data/pidg_train.jsonl --base-model assets/Qwen2.5-Coder-7B-Instruct --output data/encoded/train.pidg.jsonl
python scripts/train_pidg.py --config configs/train.pidg.json
CUDA_VISIBLE_DEVICES=0 python scripts/train_pidg.py --config configs/train.pidg.json --execute
```

The second command validates 2,458 rows and 308 expected updates without training. The third starts LoRA fine-tuning. Use a new filename when repeating preparation. The final adapter is saved in `runs/pidg-seed42/final/`; configure that path when testing your own trained model. See [training details](docs/PIDG_TRAINING.md) and [data sources](data/SOURCES.md).

## Unit Tests

```bash
python -m unittest discover -s tests -v
```

Tests cover SCDG, input isolation, recovery, SQLite authorization, mocked API requests, checkpoint integrity/path checks, and database-setup control flow. The optional CE gradient test needs PyTorch. CI does not start OceanBase, load the 7B model, or call a SQL API.
