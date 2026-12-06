# AegisSQL

Early authorization for Text-to-SQL through **Policy-Independent Dependency Grounding (PIDG)** and **Schema-Constrained Dependency Guard (SCDG)**.

```text
Question + full database schema (+ Evidence, when available)
  -> PIDG: predict required tables and columns
  -> SCDG: preprocess, schema-validate, recover if needed, check read privileges
  -> ALLOW: Text-to-SQL generator -> native database authorization -> result
  -> DENY: skip SQL generation and return denial details
```

PIDG receives neither the requesting role nor its access policy. SCDG checks the validated column dependencies against that role's read privileges. The database independently authorizes the generated SQL under a restricted account: an early ALLOW does not guarantee that generated SQL is authorized.

This review repository includes PIDG training data/code, real model/API/database interfaces, and five executable examples. Model weights and a running OceanBase instance are external prerequisites. See [validation](docs/VALIDATION.md) and [repository scope](docs/PUBLICATION.md) for the exact scope.

## Run five examples

With Python 3.10 or later, from the repository root:

```sh
git clone https://github.com/JasonJT23/AegisSQL.git
cd AegisSQL
python scripts/demo.py
```

No package installation, GPU, API key or database service is needed. The command should end with `"passed": true`.

**PIDG responses and generated SQL are explicit fixtures in these offline examples.** SCDG preprocessing, schema validation and privilege checking execute, followed by real SQLite native authorization for allowed requests. These examples demonstrate control flow; they do not measure model accuracy or OceanBase performance.

| Example | Expected result |
|---|---|
| Reader asks for names and departments | `ANSWER`, three rows |
| Reader asks for salaries | `POLICY_DENY`, zero SQL calls |
| HR asks for names and salaries | `ANSWER`, three rows |
| Reader asks for names ordered by salary | `POLICY_DENY`, including the ordering dependency |
| Declared dependencies allow names, but generated SQL reads salary | `DB_AUTH_DENY` after early ALLOW |

## Install for training or real inference

```sh
python -m venv .venv
. .venv/bin/activate
python -m pip install -e '.[model,api,oceanbase,train]'
```

The activation command is for a POSIX shell; use the corresponding Scripts activation on Windows. A core-only installation (`python -m pip install -e .`) supports `aegissql demo` and CPU tests; the optional Torch loss test requires Torch.

Configuration paths are relative to the configuration file's directory. No original machine path or credential is required.

## Real PIDG, SQL generation and database execution

1. Obtain Qwen2.5-Coder-7B-Instruct and the industrial PIDG CE seed42 adapter following [model preparation](docs/PIDG_MODELS.md). The adapter can also be trained using the included data.
2. Edit `configs/infer.sqlite.json`: set the base/adapter paths, SQL provider URL and model ID. Set the API key in the configured `AEGISSQL_API_KEY` environment variable.
3. Select exactly one available GPU using `CUDA_VISIBLE_DEVICES`, then run:

```sh
python scripts/infer.py --config configs/infer.sqlite.json --input examples/request.json --execute-live
```

This path loads the actual PIDG model, performs SCDG processing and recovery, calls the SQL API only after early ALLOW, and executes against the tiny SQLite database. To use OceanBase, configure restricted accounts and the example schema using [database setup](docs/DATABASE.md), then run:

```sh
python scripts/infer.py --config configs/infer.oceanbase.json --input examples/request.json --execute-live
```

Initial PIDG generation has a 320-token budget. Unresolved outputs trigger up to three recoveries with budgets 512/1024/1024; only the last uses schema-token FSM constraints. Final unresolved outputs return `DEPENDENCY_FAILURE` with zero SQL calls. See [system design](docs/SYSTEM_DESIGN.md) and [paper-to-code mapping](docs/PAPER_ALIGNMENT.md).

The real GPU/API/OceanBase path has not been executed during this source preparation. The portable Transformers interface does not reproduce the original vLLM latency measurements.

## Train PIDG

`data/pidg_train.jsonl` contains 2,458 positive supervision examples from the frozen Spider-derived training source. Inputs contain the question and full schema, without role/access-policy information. Targets serialize gold-SQL table and column dependencies, including joins, filters, grouping, ordering and aggregation, as separately sorted lists with `table.column` names. PIDG uses LoRA supervised fine-tuning with token-level cross-entropy.

After obtaining the matching tokenizer/base:

```sh
python -m aegissql prepare-training --source data/pidg_train.jsonl --base-model assets/Qwen2.5-Coder-7B-Instruct --output data/encoded/train.pidg.jsonl
python scripts/train_pidg.py --config configs/train.pidg.json
```

The second command validates data without training. To explicitly start GPU training:

```sh
python scripts/train_pidg.py --config configs/train.pidg.json --execute
```

The recipe is seed42, two epochs, 308 updates, micro-batch 2 with accumulation 8, LoRA rank64/alpha128/dropout0.05 and learning rate 2e-4. The original supervised-token normalization and sequential sampling are retained. [Training details](docs/PIDG_TRAINING.md) cover precision, checkpoints and resume.

## Paper-to-code organization

| Paper component | Implementation |
|---|---|
| PIDG model and role-independent inputs | `src/aegissql/pidg.py`, `pidg_prompt.py`, `pipeline.py` |
| PIDG SFT | `src/aegissql/pidg_training.py`, `pidg_sft/`, `scripts/train_pidg.py` |
| SCDG preprocessing and schema validation | `src/aegissql/scdg/dependency_guard.py`, `schema_validation.py` |
| SCDG final schema-constrained recovery | `src/aegissql/scdg/recovery_fsm.py`, `schema_fsm.py` |
| SCDG privilege checking | `src/aegissql/scdg/privilege_check.py`, `privileges.py` |
| Text-to-SQL generation | `src/aegissql/sql_generator.py` |
| Native database authorization/execution | `src/aegissql/database.py` |

The serialized `<GROUNDING>` marker is retained to stay compatible with the training targets and original model. It represents PIDG dependencies. Source lineage and renamed modules are recorded in `PROVENANCE.csv`.

## Validation and scope

```sh
python scripts/validate_release.py
```

This runs CPU checks and examples in a fresh isolated environment. It never starts training, downloads weights, calls an API or connects to OceanBase. Completed checks are recorded in `VALIDATION.json`.

The repository supports Ours training/inference and small examples. It does not yet automate every baseline or regenerate every historical E1–E4 table. [Paper alignment notes](docs/PAPER_ALIGNMENT.md) identify the retained count-empty case and other details that the supplied pseudocode should clarify. Licensing, data redistribution and model-download metadata remain listed in [publication status](docs/PUBLICATION.md).
