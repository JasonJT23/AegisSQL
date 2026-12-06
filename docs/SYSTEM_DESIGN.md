# AegisSQL system design

The public component names follow the paper: Policy-Independent Dependency Grounding (PIDG) and Schema-Constrained Dependency Guard (SCDG).

## PIDG

`pidg.py` loads Qwen2.5-Coder-7B-Instruct with the industrial CE seed42 LoRA adapter. `Request.pidg_input()` in `pipeline.py` admits only the question, full schema, optional Evidence and a role-policy-free instruction. No requesting role, access policy, gold SQL or fixture response is passed to model generation. Evidence is retained when available in the benchmark schema context.

The model is trained to emit separately sorted table and column lists in a `<GROUNDING>` block. Qualified `table.column` names distinguish identically named columns. The marker and model-facing prompt text are preserved for compatibility with original training and inference.

`pidg_training.py` and `pidg_sft/` retain the original CE computation, supervised causal shift and accumulation-window token normalization. The public trainer selects CE with coefficient zero; auxiliary objective helpers remain in its historical import closure but are not enabled. Dataset messages and order are unchanged. See [PIDG training](PIDG_TRAINING.md).

## SCDG

`scdg/dependency_guard.py` extracts the predicted lists, removes surrounding fences, normalizes exact case/quote matches, and validates against actual schema objects through `schema_validation.py`. Invalid names are recorded and excluded; no fuzzy nearest-name substitution is used. Structurally complete predictions with at least one validated column can proceed even when other names are invalid. Truncated/incomplete generations require recovery.

The initial PIDG budget is 320 tokens. Recovery budgets are 512, 1024 and 1024. The first two recoveries use unconstrained generation; the last uses `RecoveryFSM` through a Transformers logits processor. Its vocabulary comes from schema identifiers; only question/schema/budget information is available to recovery. The constrained output is validated again.

`scdg/privilege_check.py` checks every validated column. Either an explicit column SELECT grant or a containing-table SELECT grant is sufficient. The predicted table list adds no separate table-authorization requirement. Final dependency failure and policy denial both skip SQL generation; their diagnostics remain distinct.

The original implementation also accepts certain recognized pure-count outputs with no column dependencies. This retained behavior and the manuscript difference are documented in [paper alignment](PAPER_ALIGNMENT.md).

## SQL generation and database authorization

After SCDG ALLOW, `sql_generator.py` sends the original question, full schema and validated dependencies to an explicitly configured SQL API. `database.py` executes under a restricted OceanBase account, whose native grants remain authoritative. Policies in this CLI are trusted operator configuration; deployments must bind authenticated identity to the corresponding real database account and policy.

An existing one-time COUNT rewrite can follow native permission errors 1142/1143 under the same account. It adds no SQL API request. This engineering behavior is NULL-sensitive and is neither a semantic-equivalence guarantee nor a paper contribution.

## Portable source scope

The fixture backend supplies explicit PIDG/SQL responses for offline examples; SCDG and SQLite authorization execute. Real Transformers/PEFT, SQL API and OceanBase backends are separate. Model weights, credentials and services are not bundled. Real GPU inference/training and API/OceanBase acceptance remain unvalidated here.

The portable model backend differs from the original vLLM service deployment; no historical latency equivalence is claimed. Full baseline/E1–E4 reproduction and automatic effective-grant discovery are outside this candidate's tested scope. Original experiment code, results, Research artifacts and the five transfer ZIPs are unchanged.
