# AegisSQL: Dependency-Aware Early Authorization for Text-to-SQL Services

**AegisSQL** provides early authorization for Text-to-SQL services, using **OceanBase** as its backend. It identifies the tables and columns required by a request, checks the user's read privileges before SQL generation, and sends allowed requests to the SQL backend. OceanBase independently authorizes the generated SQL under a restricted account.

The framework combines **Policy-Independent Dependency Grounding (PIDG)** with **Schema-Constrained Dependency Guard (SCDG)**. PIDG identifies dependencies from the question and full schema without role permissions as inputs; SCDG validates schema names, recovers unusable predictions, and checks privileges deterministically.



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




## Quick Start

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

Use Python 3.10 or later. The commands below use Bash on Linux. PIDG inference requires a CUDA GPU and a compatible PyTorch build. Install Docker Engine with the Docker Compose plugin to run the OceanBase example in Step 2.

```bash
git clone https://github.com/JasonJT23/AegisSQL.git
cd AegisSQL
python -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
python -m pip install -e .
```

### 2. Set up OceanBase

Start a local OceanBase instance to execute generated SQL and verify database permissions. When prompted, set a tenant administrator password for database initialization.

```bash
read -rsp "OceanBase tenant password: " OB_TENANT_PASSWORD
export OB_TENANT_PASSWORD
printf '\n'
docker compose -f configs/oceanbase.compose.yml up -d
docker compose -f configs/oceanbase.compose.yml logs -f
```

Wait for `boot success!`, then press Ctrl+C to leave the log viewer. The container keeps running. This official MINI test image binds the SQL port to `127.0.0.1:2881`; initialization can take several minutes. 

When prompted, set a separate password for the restricted reader account. Run the following commands to create a three-row staff table and the reader account, then verify that the account can read names and departments but cannot access salary:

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

The setup helper uses the tenant administrator only for initialization. It then connects as the reader, verifies access to names/departments, and checks that reading salary is denied by OceanBase. For an existing OceanBase instance or a different tenant, see [database setup](docs/DATABASE.md).

### 3. Download the base and fine-tuned checkpoint

```bash
hf download Qwen/Qwen2.5-Coder-7B-Instruct --local-dir assets/Qwen2.5-Coder-7B-Instruct
python scripts/download_checkpoint.py
```

The [fine-tuned checkpoint](https://github.com/JasonJT23/AegisSQL/releases/tag/quick-test-v1) is available in Releases. The download script automatically downloads and combines the six archive parts, verifies their integrity, and installs the adapter in `assets/pidg-finetuned/`. The inference configuration already uses this path.

Use this checkpoint with the base model to run the example in Step 4. See [model details](docs/PIDG_MODELS.md) for offline installation and checkpoint details.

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







## Optional: Train PIDG

After installing dependencies and downloading the base model:

```bash
python -m aegissql prepare-training --source data/pidg_train.jsonl --base-model assets/Qwen2.5-Coder-7B-Instruct --output data/encoded/train.pidg.jsonl
python scripts/train_pidg.py --config configs/train.pidg.json
CUDA_VISIBLE_DEVICES=0 python scripts/train_pidg.py --config configs/train.pidg.json --execute
```

The second command validates 2,458 rows and 308 expected updates without training. The third starts LoRA fine-tuning. Use a new filename when repeating preparation. The final adapter is saved in `runs/pidg-seed42/final/`; configure that path when testing your own trained model. See [training details](docs/PIDG_TRAINING.md) and [data sources](data/SOURCES.md).

