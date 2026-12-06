# Paper-to-code alignment

This mapping follows the supplied System Design section. Component names, package paths, public classes, fixture fields and configuration names use PIDG/SCDG. The source refactor preserves the existing experimental behavior; it does not silently introduce a new method to match simplified pseudocode.

| Paper term or operation | Code |
|---|---|
| Policy-Independent Dependency Grounding (PIDG) | `LocalPIDG` in `src/aegissql/pidg.py` |
| Role-independent question/full-schema input | `Request.pidg_input()` and `pidg_messages()` in `pipeline.py` |
| Gold table/column supervision, 2,458 sources | `data/pidg_train.jsonl`, `pidg_training.py` |
| LoRA SFT with token-level CE | `pidg_training.py`, `pidg_sft/sft_objective.py` |
| Schema-Constrained Dependency Guard (SCDG) | `SchemaConstrainedDependencyGuard` in `scdg/dependency_guard.py` |
| Preprocessing and exact schema validation | `scdg/schema_validation.py` and `dependency_guard.py` |
| Partial acceptance of valid columns | `validated_columns` with `VALID_NONEMPTY` |
| Recovery, final schema-constrained decoding | Recovery loop in `pipeline.py`, `scdg/recovery_fsm.py` |
| Column/table read grants | `scdg/privilege_check.py`, `scdg/privileges.py` |
| Skip generation after early denial | `pipeline.run()`, `sql_calls == 0` |
| Text-to-SQL generator | `sql_generator.SQLAPI` |
| OceanBase native authorization | `database.OceanBaseExecutor` with restricted credentials |

## Details to reconcile in the manuscript

1. **Recovery count.** The supplied section contains two SCDG algorithms with the same label. Its first algorithm has one constrained regeneration; its final algorithm has K recoveries with only the last constrained. The implementation follows the latter structure, with K=3 and budgets 512/1024/1024. Retain one algorithm and state these budgets. Incomplete/truncated generations also trigger recovery even when an extracted prefix contains valid columns.
2. **Empty dependency lists for counting.** Existing experimental code has a `VALID_EMPTY` path for recognized pure-count questions. The supplied pseudocode instead requires a nonempty validated column set and would recover/reject all empty sets. This source retains the existing path, covered by a regression test. The manuscript should describe this exception, or a separately authorized method change and re-evaluation would be needed. Native database authorization still applies to generated count SQL.
3. **Failure versus policy denial.** Exhausted recovery returns a DENY authorization diagnostic plus top-level `DEPENDENCY_FAILURE`, with zero SQL calls. An actual privilege failure returns `POLICY_DENY` and inaccessible columns. A dependency failure cannot truthfully report an inaccessible column that was never resolved.
4. **Optional Evidence.** Frozen benchmark messages may include Evidence in the schema context. PIDG and recovery retain it while excluding role/access-policy information. The q/schema notation can remain abstract, but the implementation description should mention available Evidence.
5. **CE normalization.** The paper writes a sum of target-token negative log probabilities. The original trainer normalizes by supervised causal tokens across each accumulation window. This retains token-level CE rather than giving every example equal weight; specify the normalization when describing reproducible training details.

`<GROUNDING>` is a serialization marker, not a separate system component. Its spelling and all training messages are unchanged so the original adapter remains compatible. Historical source identifiers remain only in provenance/frozen metadata where necessary for traceability; they are not public component names.

The offline fixtures validate authorization/control flow. They do not establish PIDG accuracy, full OceanBase integration or historical paper numbers. No manuscript source or historical experiment implementation was changed in this terminology task.
