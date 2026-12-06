
import hashlib
import json
import math
from pathlib import Path


def digest(path):
    h = hashlib.sha256()
    with Path(path).open("rb") as f:
        for block in iter(lambda: f.read(4 * 1024 * 1024), b""):
            h.update(block)
    return h.hexdigest()


def encode_messages(messages, tokenizer, max_length):
    prompt = tokenizer.apply_chat_template(messages[:-1], tokenize=False, add_generation_prompt=True)
    full = tokenizer.apply_chat_template(messages, tokenize=False, add_generation_prompt=False)
    if not full.startswith(prompt):
        raise ValueError("Chat-template prompt boundary mismatch")
    encoded = tokenizer(full, add_special_tokens=False, return_offsets_mapping=True)
    if len(encoded["input_ids"]) > max_length:
        raise ValueError("Training example exceeds max_length; no truncation permitted")
    labels = [-100 if end <= len(prompt) else token
              for token, (_, end) in zip(encoded["input_ids"], encoded["offset_mapping"])]
    if not any(v != -100 for v in labels[1:]):
        raise ValueError("No supervised causal tokens")
    return {"input_ids": encoded["input_ids"], "attention_mask": [1] * len(labels), "labels": labels,
            "negatives": [], "edit_groups": []}


def validate_encoded(row, max_length):
    keys = ("input_ids", "attention_mask", "labels")
    if any(not isinstance(row.get(k), list) for k in keys):
        raise ValueError("Encoded row is missing token arrays")
    n = len(row["input_ids"])
    if n < 2 or n > max_length or any(len(row[k]) != n for k in keys):
        raise ValueError("Invalid encoded lengths; input is never truncated")
    if not any(v != -100 for v in row["labels"][1:]):
        raise ValueError("No supervised tokens")
    return {**{k: row[k] for k in keys}, "source_key": row.get("source_key"), "negatives": [], "edit_groups": []}


def prepare(source, output, base_model, max_length=2560):
    from transformers import AutoTokenizer
    tokenizer = AutoTokenizer.from_pretrained(base_model, local_files_only=True)
    output = Path(output)
    if output.exists():
        raise FileExistsError("Select a new encoded output file")
    rows = []
    with Path(source).open() as f:
        for line in f:
            row = json.loads(line)
            messages = row["messages"]
            if [m["role"] for m in messages] != ["system", "user", "assistant"]:
                raise ValueError("Expected system/user/assistant supervision")
            if "##Role Access Policy" in messages[1]["content"]:
                raise ValueError("Grounding training input contains a role policy")
            item = encode_messages(messages, tokenizer, max_length)
            rows.append(dict(item, source_key=row.get("source_key")))
    output.parent.mkdir(parents=True, exist_ok=True)
    temporary = output.with_name(output.name + ".writing")
    with temporary.open("w") as f:
        for row in rows:
            f.write(json.dumps(row, ensure_ascii=False) + "\n")
    temporary.replace(output)
    report = {"rows": len(rows), "source_sha256": digest(source), "encoded_sha256": digest(output),
              "max_length": max_length, "max_observed_length": max(len(r["input_ids"]) for r in rows),
              "tokenizer": "local base model; preserve its version", "model_inference_performed": False}
    output.with_suffix(".manifest.json").write_text(json.dumps(report, indent=2) + "\n")
    return report


def validate_data(config, root):
    path = (root / config["data"]).resolve()
    expected = config.get("data_sha256")
    actual = digest(path)
    if expected and actual != expected:
        raise ValueError("Encoded data SHA256 mismatch")
    rows = []
    with path.open() as f:
        for line in f:
            rows.append(validate_encoded(json.loads(line), int(config.get("max_length", 2560))))
    if not rows or len(rows) != int(config["sources"]):
        raise ValueError("Training source count mismatch")
    steps = math.ceil(math.ceil(len(rows) / int(config["micro_batch"])) / int(config["gradient_accumulation"])) * int(config["epochs"])
    if steps != int(config["optimizer_steps"]):
        raise ValueError("Epoch/batch settings disagree with optimizer_steps")
    return rows, {"rows": len(rows), "encoded_sha256": actual, "expected_updates": steps,
                  "max_observed_length": max(len(r["input_ids"]) for r in rows)}


def train(config, root, *, execute=False, resume=None, max_steps=None):
    rows, audit = validate_data(config, root)
    if not execute:
        return {**audit, "status": "DATA_VALIDATED_NO_TRAINING", "execute_required": True}
    import os
    import torch
    from transformers import AutoTokenizer, AutoModelForCausalLM, Trainer, TrainingArguments, TrainerCallback, set_seed
    from peft import LoraConfig, TaskType, get_peft_model
    from .pidg_sft.sft_objective import Collator, make_trainer
    if not os.environ.get("CUDA_VISIBLE_DEVICES") or not torch.cuda.is_available() or torch.cuda.device_count() != 1:
        raise ValueError("Explicitly select one CUDA GPU; no CPU or batch fallback")
    if config.get("objective") != "ce" or config.get("coefficient", 0) != 0:
        raise ValueError("Industrial CLI supports the fixed CE objective only")
    output = (root / config["output"]).resolve()
    steps = int(max_steps or config["optimizer_steps"])
    if steps < 1 or steps > int(config["optimizer_steps"]):
        raise ValueError("Invalid smoke max_steps")
    identity = {"config": config, "data": audit, "actual_steps": steps, "smoke_only": max_steps is not None}
    if output.exists() and any(output.iterdir()):
        if resume is None:
            raise FileExistsError("Output exists; select a new path or explicitly resume the same identity")
        if json.loads((output / "run_identity.json").read_text()) != identity:
            raise ValueError("Resume identity mismatch")
    output.mkdir(parents=True, exist_ok=True)
    (output / "run_identity.json").write_text(json.dumps(identity, indent=2) + "\n")
    set_seed(int(config["seed"]))
    torch.set_num_threads(4)
    torch.cuda.set_per_process_memory_fraction(float(config.get("memory_fraction", 0.45)), 0)
    base = str((root / config["base_model"]).resolve())
    tokenizer = AutoTokenizer.from_pretrained(base, local_files_only=True)
    tokenizer.pad_token = tokenizer.pad_token or tokenizer.eos_token
    model = AutoModelForCausalLM.from_pretrained(base, torch_dtype=torch.bfloat16, local_files_only=True)
    model = get_peft_model(model, LoraConfig(task_type=TaskType.CAUSAL_LM, r=64, lora_alpha=128,
        lora_dropout=0.05, bias="none", target_modules=["q_proj", "k_proj", "v_proj", "o_proj", "gate_proj", "up_proj", "down_proj"]))
    for parameter in model.parameters():
        if parameter.requires_grad:
            parameter.data = parameter.data.float()
    model.config.use_cache = False
    model.enable_input_require_grads()

    class Data:
        def __len__(self): return len(rows)
        def __getitem__(self, i): return rows[i]

    class Retention(TrainerCallback):
        def on_save(self, args, state, control, **kwargs):
            checkpoints = sorted(output.glob("checkpoint-*"), key=lambda p: int(p.name.split("-")[-1]))
            for path in checkpoints[:-2]:
                for name in ("optimizer.pt", "scheduler.pt"):
                    (path / name).unlink(missing_ok=True)

    args = TrainingArguments(output_dir=str(output), num_train_epochs=int(config["epochs"]),
        max_steps=steps if max_steps is not None else -1, per_device_train_batch_size=int(config["micro_batch"]),
        gradient_accumulation_steps=int(config["gradient_accumulation"]), learning_rate=float(config["learning_rate"]),
        warmup_steps=0 if max_steps is not None else math.ceil(0.03 * int(config["optimizer_steps"])), lr_scheduler_type="cosine", bf16=False,
        gradient_checkpointing=True, gradient_checkpointing_kwargs={"use_reentrant": False},
        save_strategy="steps", save_steps=32, save_total_limit=None, logging_steps=4, report_to="none",
        remove_unused_columns=False, dataloader_num_workers=0, dataloader_pin_memory=False,
        seed=int(config["seed"]), data_seed=int(config["seed"]), optim="adamw_torch", disable_tqdm=True)
    trainer = make_trainer(Trainer)(model=model, args=args, train_dataset=Data(),
        data_collator=Collator(tokenizer.pad_token_id), objective="ce", coefficient=0.0, callbacks=[Retention()])

    model.gradient_checkpointing_enable(gradient_checkpointing_kwargs={"use_reentrant": False})
    worst = sorted(rows, key=lambda r: len(r["input_ids"]), reverse=True)[:int(config["micro_batch"])]
    import random
    import numpy as np
    rng_state = (random.getstate(), np.random.get_state(), torch.get_rng_state(), torch.cuda.get_rng_state_all())
    try:
        batch = trainer._prepare_inputs(Collator(tokenizer.pad_token_id)(worst))
        model.train()
        loss = trainer.compute_loss(model, batch)
        loss.backward()
        model.zero_grad(set_to_none=True)
        del loss, batch
        torch.cuda.empty_cache()
        random.setstate(rng_state[0])
        np.random.set_state(rng_state[1])
        torch.set_rng_state(rng_state[2])
        torch.cuda.set_rng_state_all(rng_state[3])
        (output / "batch_probe.json").write_text(json.dumps({"status": "PASS", "micro_batch": len(worst),
            "gradient_checkpointing": "non_reentrant", "longest_lengths": [len(r["input_ids"]) for r in worst]}, indent=2) + "\n")
        result = trainer.train(resume_from_checkpoint=str(Path(resume).resolve()) if resume else None)
    except torch.cuda.OutOfMemoryError:
        (output / "HOLD.json").write_text(json.dumps({"status": "HOLD_MATCHED_CONFIGURATION", "reason": "CUDA OOM; batch and precision retained"}) + "\n")
        raise
    if trainer.state.global_step != steps or not math.isfinite(result.training_loss):
        raise ValueError("Training did not complete the declared number of finite updates")
    trainer.save_model(str(output / "final"))
    tokenizer.save_pretrained(str(output / "final"))
    report = {"status": "SMOKE_COMPLETE" if max_steps is not None else "TRAINING_COMPLETE",
              "global_step": trainer.state.global_step, "loss": result.training_loss,
              "adapter_sha256": digest(output / "final/adapter_model.safetensors"), "identity": identity}
    (output / "result.json").write_text(json.dumps(report, indent=2) + "\n")
    return report
