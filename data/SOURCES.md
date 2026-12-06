# Training data source

The local candidate includes2,458 positive PIDG examples in pidg_train.jsonl. They are derived from the existing frozen Spider-derived training source, with positive dependency targets selected in the original fixed-four source order.

Only source_key and system/user/assistant messages are distributed in this file. Role variants, permission policies, raw Gold SQL fields, model predictions and negative training branches are omitted. The assistant's Gold dependency target is supervised training output, not an inference input.

Original source hashes and the candidate dataset SHA are recorded in pidg_train.manifest.json. Tokenizer-only local validation matched all original positive input_ids, attention_mask and labels exactly. No original dataset or experiment artifact was changed.

See the [Spider source](https://github.com/taoyds/spider) for upstream dataset documentation. The owner must confirm the applicable data terms and redistribution rights before making this local candidate public; no new dataset license is invented here.
