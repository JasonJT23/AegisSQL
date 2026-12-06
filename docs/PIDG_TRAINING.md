# PIDG supervised fine-tuning

All local paths are relative to the repository or, for JSON configuration fields, the configuration file's directory.

## Data and objective

`data/pidg_train.jsonl` contains the 2,458 original source keys, in frozen order, with only system/user/assistant messages. Original positive dependency targets are selected using the fixed-four source's positive_dependency. Negative examples, roles, permission policies and Gold SQL are not supplied to CE input. The assistant target is the canonical GROUNDING block.

Source hashes are in `data/pidg_train.manifest.json`. Redistribution of the originating benchmark material must be confirmed before public release. This is a local candidate, not an assertion that a new license has been granted.

The encoder uses the original fast-tokenizer offset boundary and refuses truncation. Keep the same base tokenizer/chat template. The local validation can compare every positive token array against the original frozen encoded artifact without training a model.

## Recipe

| Setting | Value |
|---|---|
| Objective | CE only, coefficient0; no multi-rank |
| Source/epoch/seed | 2458 / 2 / 42 |
| Updates | 308 |
| Batch | micro2, gradient accumulation8 |
| LoRA | r64, alpha128, dropout0.05; q/k/v/o/gate/up/down |
| Base/adapter precision | BF16 / FP32 |
| LR / schedule | 2e-4 / cosine, ceil(0.03×308) warmup steps |
| Maximum sequence | 2560, no truncation |
| Sampler | sequential, preserving source order |
| Checkpointing | non-reentrant; every32 optimizer updates |

`src/aegissql/pidg_sft/sft_objective.py` and its dependencies retain the original computation, with imports and documentation renamed for this release. The CLI explicitly selects CE, not the other historical objectives present in that dependency closure. CE uses the number of supervised causal tokens across the gradient accumulation window; it is not a mean of independently normalized micro-batches.

## Commands

```sh
python -m aegissql prepare-training --source data/pidg_train.jsonl --base-model assets/Qwen2.5-Coder-7B-Instruct --output data/encoded/train.pidg.jsonl
python scripts/train_pidg.py --config configs/train.pidg.json
```

The second command validates rows, lengths and expected updates without loading a model. Full training requires `--execute` and exactly one explicitly selected visible CUDA GPU. It probes the longest matched micro-batch with non-reentrant checkpointing before training. OOM produces HOLD rather than changing the batch, precision or data.

Select a new output directory in the JSON configuration for independent runs. Resume only with the same identity:

```sh
python scripts/train_pidg.py --config configs/train.pidg.json --execute --resume runs/pidg-seed42/checkpoint-32
```

For a short real GPU smoke run, first use a separate output directory and add `--max-steps 1`. It is labeled SMOKE_COMPLETE, uses zero warmup, and is not the paper recipe or a paper result. No such real GPU run was executed during this task.

The two latest checkpoints retain optimizer/scheduler state; older checkpoint weights remain. The public storage interval is32 updates per current engineering rule, while the historical training script stored more frequently. This storage change is not a new training objective.

## Scope

The training implementation and data preparation are provided. No claim of new matched model accuracy, full GPU acceptance or byte-identical retraining is made. The historical CE checkpoint can be distributed separately with its original SHA. Baseline RoleSFT training and the Research multi-rank method are not this CLI's objective.
