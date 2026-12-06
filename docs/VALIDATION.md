# Validation scope

## Review checkout, 2026-12-06

The comment-free review checkout was checked locally with Python 3.12.14. Twelve existing CPU tests passed; the optional Torch loss/gradient test was skipped because Torch was unavailable. All five offline examples passed and their outputs matched the base copy. All 31 Python files parsed successfully, and their syntax trees matched the base after removing explanatory docstrings. These checks did not load model weights, start training, call an external API or connect to OceanBase. The earlier candidate checks below remain historical records with their original scope.

The independent runner `scripts/validate_release.py` records stage status, timing and failure reasons in .validation/state.json and publishes VALIDATION.json only after all requested checks pass.

Planned checks: source syntax and Markdown size; CPU unit tests; five fixture cases in an empty working directory with a new standard-library-only virtual environment; optional local tokenizer encoding with exact positive-token comparison to the original frozen training file; optional offline wheel build and demo from that wheel.

CPU unit tests cover native SQLite authorization (including ORDER BY and rejected writes), zero-network demo, role/policy/Gold isolation from PIDG, recovery budgets and third-attempt FSM flag, dependency failure handling, original schema FSM closure, explicit API authorization and CE gradient-accumulation normalization.

The tokenizer check only loads tokenizer files. The loss check uses a tiny random CPU neural layer, not the7B model or a new paper experiment. No GPU training, real model generation, remote API or OceanBase connection is run by this validation.

Check the generated VALIDATION.json for actual completed results; the list above is not a pre-filled PASS claim. Real GPU training/inference, published-checkpoint download, API-provider compatibility, actual OceanBase grants and full E1–E4 reproduction remain unvalidated.

## Local results, 2026-11-29

- Thirteen CPU unit tests passed, including the PIDG CE window-normalized loss and gradient comparison.
- Five fixture cases passed in a fresh virtual environment without third-party packages, from an empty working directory.
- All2,458 positive sequences matched the historical encoded artifact exactly in source key, input_ids, attention_mask and labels. Tokenizer-only preparation/comparison took about24 seconds in this environment; no model weights were loaded.
- The declared recipe validated to308 updates. Maximum observed positive sequence length was1,035 tokens.
- A wheel built without network access, and all five cases also passed using the wheel in a fresh isolated interpreter.
- No7B generation/training, external API request or OceanBase connection was performed. No new paper experiment was started.

These results are the recorded local checks for this candidate, not a promise of byte-identical retraining or a measurement of the paper's end-to-end latency.

## PIDG/SCDG terminology revision

The default README and all release documentation/comments are English. Public module, class, configuration and data filenames follow the paper. The source training JSONL SHA remains unchanged. Eighteen dependency-prediction cases and seventy-two policy comparisons matched the historical processing and authorization outputs, excluding renamed version metadata. Additional tests cover exact canonicalization with partial acceptance, table-level grants and the retained pure-count empty case. See [paper alignment](PAPER_ALIGNMENT.md) for manuscript details that remain to be reconciled.
