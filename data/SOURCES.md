# Training data source

`pidg_train.jsonl` contains 2,458 positive PIDG examples derived from the frozen Spider-based training source. Positive dependency targets retain their original source order.

Only source_key and system/user/assistant messages are distributed in this file. Role variants, permission policies, raw Gold SQL fields, model predictions and negative training branches are omitted. The assistant's Gold dependency target is supervised training output, not an inference input.

Dataset and original source hashes are recorded in `pidg_train.manifest.json`. The data contains dependency-prediction supervision, not historical model outputs or evaluation results.

See the [Spider source](https://github.com/taoyds/spider) for upstream dataset documentation and terms. This repository does not grant a new license for the originating benchmark material.
