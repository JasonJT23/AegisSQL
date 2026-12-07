# Model assets

## Base

Obtain [Qwen2.5-Coder-7B-Instruct](https://huggingface.co/Qwen/Qwen2.5-Coder-7B-Instruct), preserving the original full precision weights, tokenizer and chat template. Store it in `assets/Qwen2.5-Coder-7B-Instruct/`.

The upstream revision matching the historical local copy has not yet been confirmed. `models/registry.json` includes historical per-file hashes from the original frozen inventory. A current main revision is not automatically identical. Resolve the revision and compare required weight/config/tokenizer hashes before claiming historical reproduction.

`scripts/download_base.py` requires an explicit verified revision and only downloads when invoked by the user:

```sh
python scripts/download_base.py --revision VERIFIED_COMMIT --output assets/Qwen2.5-Coder-7B-Instruct
```

VERIFIED_COMMIT is a placeholder, not an executable revision. The offline examples and tests never invoke this helper.

## Fine-tuned quick-test checkpoint

Download the [fine-tuned checkpoint](https://github.com/JasonJT23/AegisSQL/releases/tag/quick-test-v1) and install it locally:

```sh
python scripts/download_checkpoint.py
```

The release contains six transport parts of one approximately 600 MB ZIP. The helper downloads and combines them automatically, verifies every part, the complete archive, and every extracted file against `models/registry.json`, then installs the adapter in `assets/pidg-finetuned/`. Downloaded parts are retained for retry after a transfer failure and removed after successful installation. Both inference configurations use this directory by default. The base model is downloaded separately. This LoRA checkpoint is intended for simple functional tests, not a claim of reproducing the paper's experimental measurements.

For an offline archive, use `python scripts/download_checkpoint.py --archive /path/to/pidg-finetuned.zip`. Existing matching files are retained; different existing files are not overwritten.

## Historical experimental adapter

The original experimental PIDG adapter is CE epoch2 seed42 final, 308 updates over 2,458 sources. Its public download URL is currently unset. The quick-test checkpoint is a separate testing artifact; do not use a smoke run as evidence of reproducing historical tables.

Place an author-provided original adapter in `assets/pidg-ce-seed42/`, including adapter_model.safetensors and adapter_config.json. Alternatively run the provided training path, record the new model identity and use that output in the inference configuration. Retrained weights are not automatically byte-identical to the historical model.

No model weights or connection credentials are included in this repository. Record the SHA256 of separately obtained model assets.
