# Model assets

## Base

Obtain [Qwen2.5-Coder-7B-Instruct](https://huggingface.co/Qwen/Qwen2.5-Coder-7B-Instruct), preserving the original full precision weights, tokenizer and chat template. Store it in `assets/Qwen2.5-Coder-7B-Instruct/`.

The upstream revision matching the historical local copy has not yet been confirmed. `models/registry.json` includes historical per-file hashes from the original frozen inventory. A current main revision is not automatically identical. Resolve the revision and compare required weight/config/tokenizer hashes before claiming historical reproduction.

`scripts/download_base.py` requires an explicit verified revision and only downloads when invoked by the user:

```sh
python scripts/download_base.py --revision VERIFIED_COMMIT --output assets/Qwen2.5-Coder-7B-Instruct
```

VERIFIED_COMMIT is a placeholder, not an executable revision. The demo and validation never invoke this helper.

## PIDG LoRA adapter

The original PIDG model is CE epoch2 seed42 final, 308 updates over2,458 sources. It is separate from Research seed43 and RoleSFT. Its public download URL is currently unset. Do not invent a URL or substitute another adapter.

Place an author-provided original adapter in `assets/pidg-ce-seed42/`, including adapter_model.safetensors and adapter_config.json. Alternatively run the provided training path, record the new model identity and use that output in the inference configuration. Retrained weights are not automatically byte-identical to the historical model.

Large weights should be separate release/model-hosting assets with SHA256, rather than ordinary Git source files. No model weights or connection credentials are included in this candidate.
