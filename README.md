# AegisSQL: Dependency-Aware Early Authorization for Text-to-SQL Services

This repository implements **AegisSQL**, an early authorization framework for Text-to-SQL services. Instead of generating SQL for every request, it predicts required tables and columns, checks the requesting role's read privileges, and forwards allowed requests to the Text-to-SQL backend. The database independently authorizes the generated SQL before execution.

AegisSQL combines **Policy-Independent Dependency Grounding (PIDG)** and **Schema-Constrained Dependency Guard (SCDG)**. The paper evaluates this design on OceanBase using public benchmarks and simulated enterprise workloads.

## Key Features

- **Policy-independent prediction:** PIDG predicts required tables and columns from the question, full schema, and evidence, without role permissions as inputs.
- **Deterministic privilege checking:** SCDG normalizes names, validates them against the schema, recovers unusable predictions, and checks read privileges explicitly.
- **Early rejection:** Requests denied by SCDG skip Text-to-SQL generation.
- **Native database enforcement:** OceanBase independently authorizes generated SQL under a restricted account; early ALLOW does not replace this check.

```text
Question + full schema (+ evidence)
                |
               PIDG
                |
               SCDG ---- DENY ---> Return denial
                |
              ALLOW
                |
        Text-to-SQL backend
                |
    Native database authorization ---> Query result
```

## Repository Structure

```text
AegisSQL/
├── configs/              Inference and PIDG training configurations
├── data/                 2,458 PIDG training examples and source metadata
├── docs/                 Model, training, system, and database guides
├── examples/             Example request and OceanBase setup templates
├── models/               Model identity and checksum registry
├── scripts/
│   ├── demo.py           Five offline authorization examples
│   ├── infer.py          Real PIDG, SQL API, and database inference
│   ├── train_pidg.py     Data validation and PIDG fine-tuning
│   └── download_base.py  Base-model download with an explicit revision
├── src/aegissql/
│   ├── pidg.py           PIDG model loading and generation
│   ├── scdg/             Schema validation, recovery, and privilege checks
│   ├── pipeline.py       End-to-end request processing
│   ├── sql_generator.py  Text-to-SQL API client
│   └── database.py       SQLite and OceanBase execution
├── tests/                Offline unit tests
├── requirements.txt      Training and inference dependencies
└── pyproject.toml        Package installation and optional dependencies
```

## Datasets and Evaluation

Evaluation records pair questions with roles; training is separate.

| Dataset | Records | Description | Included here |
|---|---:|---|---|
| Spider-RBAC | 6,926 | 3,683 permitted and 3,243 denied requests | No |
| BIRD-RBAC | 10,175 | 3,596 permitted and 6,579 denied requests | No |
| Simulated enterprise workload | 2,240 | 560 questions across four roles; finance, e-commerce, and personnel management | No |
| PIDG training set | 2,458 | Question/schema inputs and gold dependency supervision | `data/pidg_train.jsonl` |

**Metrics.** Access-decision F1 (**AD-F1**) measures early authorization with ALLOW as positive: `2TP / (2TP + FP + FN)`. Permitted-request execution accuracy (**PR-EX**) counts correct, authorized execution results among all permitted requests. Efficiency covers end-to-end response time and API cost in USD per 1,000 requests.

**Paper results.** Table II reports the following results with DeepSeek-V4.1-Flash:

| Dataset | AegisSQL AD-F1 | AegisSQL PR-EX |
|---|---:|---:|
| Spider-RBAC | 95.36% | 75.40% |
| BIRD-RBAC | 88.77% | 55.06% |

The examples below validate the workflow, not these benchmark results. Full evaluation datasets and all baseline runners are not included.

## Quick Start: Authorization Examples

**Requirements:** Python 3.10 or later. No model weights, GPU, API key, or database service is needed.

```bash
git clone https://github.com/JasonJT23/AegisSQL.git
cd AegisSQL
python scripts/demo.py
```

Five cases use real SQLite native authorization with fixed PIDG/SQL inputs. They check SCDG and execution behavior, not model accuracy.

| Case | Expected status | SQL-generation calls |
|---|---|---:|
| Reader requests names and departments | `ANSWER`, three rows | 1 |
| Reader requests salaries | `POLICY_DENY` | 0 |
| HR requests names and salaries | `ANSWER`, three rows | 1 |
| Reader requests names ordered by salary | `POLICY_DENY` | 0 |
| Early dependencies allow names, but SQL reads salary | `DB_AUTH_DENY` | 1 |

Expected JSON summary fields:

```json
{
  "model_inference": false,
  "network_calls": 0,
  "passed": true
}
```

Save output with `python scripts/demo.py --output runs/offline_demo.json` (new filename).

## Configure and Run Real Model Inference

### 1. Install the environment

Commands use Bash on Linux. The paper used Python 3.10.12, PyTorch 2.10.0, Transformers 4.57.6, and H800 80 GB GPUs. Select one CUDA GPU; smaller configurations are unvalidated.

```bash
python -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
python -m pip install -e .
```

Use a PyTorch CUDA build matching your GPU driver. On PowerShell, activate with `.venv\Scripts\Activate.ps1` and adapt environment-variable syntax.

### 2. Prepare the model

Download [Qwen2.5-Coder-7B-Instruct](https://huggingface.co/Qwen/Qwen2.5-Coder-7B-Instruct):

```bash
hf download Qwen/Qwen2.5-Coder-7B-Instruct --local-dir assets/Qwen2.5-Coder-7B-Instruct
```

Place the original PIDG CE seed42 LoRA adapter, including `adapter_model.safetensors` and `adapter_config.json`, in `assets/pidg-ce-seed42/`.

**The original adapter is not bundled and has no download URL here.** Obtain it from the authors or train it below. The command downloads the current base revision; historical reproduction requires the matching original revision. See [model preparation](docs/PIDG_MODELS.md).

### 3. Configure the SQL backend

Edit `configs/infer.sqlite.json`; SQLite uses the built-in staff database.

| Field | Configuration |
|---|---|
| `pidg.base_model` | `../assets/Qwen2.5-Coder-7B-Instruct` |
| `pidg.adapter` | `../assets/pidg-ce-seed42`, or your trained adapter directory |
| `sql_api.base_url` | Your compatible provider's API root, ending in `/v1` |
| `sql_api.model` | Your provider's SQL-generation model ID |
| `sql_api.api_key_env` | `AEGISSQL_API_KEY` |

Paths are relative to the configuration file. For the adapter trained below, use `../runs/pidg-seed42/final`.

Read the key without storing it in the configuration or shell command history:

```bash
read -rsp "SQL API key: " AEGISSQL_API_KEY
export AEGISSQL_API_KEY
printf '\n'
export CUDA_VISIBLE_DEVICES=0
```

### 4. Run one request

```bash
python scripts/infer.py --config configs/infer.sqlite.json --input examples/request.json --execute-live
```

The reader requests names and departments. Inspect `pidg_source` (`LOCAL_PIDG_MODEL`), `dependencies`, `authorization`, `sql_calls`, and `status`. Correct SQL returns `ANSWER` and three rows. Permission rejection returns `POLICY_DENY` with zero SQL calls; unresolved prediction returns `DEPENDENCY_FAILURE`.

This command loads the model and may call the SQL API. These real-service paths have not been validated in this checkout.

## Train PIDG

After installing dependencies and downloading the base, prepare supervision and check the encoded data:

```bash
python -m aegissql prepare-training --source data/pidg_train.jsonl --base-model assets/Qwen2.5-Coder-7B-Instruct --output data/encoded/train.pidg.jsonl
python scripts/train_pidg.py --config configs/train.pidg.json
```

The check should report `DATA_VALIDATED_NO_TRAINING`, 2,458 rows, and 308 expected updates. It does not train a model. Use a new output filename when repeating preparation.

Start LoRA training explicitly:

```bash
CUDA_VISIBLE_DEVICES=0 python scripts/train_pidg.py --config configs/train.pidg.json --execute
```

The recipe uses seed42, two epochs, micro-batch 2/accumulation 8, LoRA rank64/alpha128/dropout0.05, and learning rate `2e-4`. Set `pidg.adapter` to the output `runs/pidg-seed42/final/` for inference. Retrained weights have a new identity. See [training details](docs/PIDG_TRAINING.md) and [data sources](data/SOURCES.md).

## Run with OceanBase

The paper uses OceanBase Community Edition 5.0.1.0 in MySQL-compatible mode. In a test tenant, create the staff database with `examples/oceanbase/schema.sql` and restricted reader/HR accounts with `examples/oceanbase/grants.template.sql`, replacing password placeholders locally. See [database setup](docs/DATABASE.md).

Set `AEGISSQL_OB_USER` and `AEGISSQL_OB_PASSWORD` for the restricted account, keep `AEGISSQL_API_KEY` set, and configure the host, port, database, SQL backend, and PIDG paths in `configs/infer.oceanbase.json`. The account's native grants must match the request policy. Then run:

```bash
python scripts/infer.py --config configs/infer.oceanbase.json --input examples/request.json --execute-live
```

Database-native authorization stays enabled. Use a restricted account rather than an administrator.

## Run Unit Tests

After installing the package:

```bash
python -m unittest discover -s tests -v
```

Tests cover SCDG, input isolation, recovery, SQLite authorization, mocked API payloads, and training data. The CE gradient check requires PyTorch and otherwise skips. CI runs these offline checks, not the 7B model or paper experiments.
