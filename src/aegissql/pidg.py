
from .pipeline import pidg_messages


class FixturePIDG:

    kind = "FIXTURE_NOT_MODEL_INFERENCE"

    def __init__(self, responses):
        self.responses = iter(responses)
        self.calls = []

    def __call__(self, value, *, budget, constrained, recovery):
        self.calls.append({"input": value, "budget": budget, "constrained": constrained, "recovery": recovery})
        try:
            text = next(self.responses)
        except StopIteration:
            text = ""
        return {"text": text, "generation": {"finish_reason": "stop", "max_new_tokens": budget}}


class LocalPIDG:

    kind = "LOCAL_PIDG_MODEL"

    def __init__(self, base_model, adapter, device="cuda"):
        import os
        import torch
        from transformers import AutoTokenizer, AutoModelForCausalLM
        from peft import PeftModel
        if not adapter:
            raise ValueError("A fine-tuned PIDG LoRA adapter is required; base-only inference is not supported")
        if device.startswith("cuda"):
            if not os.environ.get("CUDA_VISIBLE_DEVICES") or torch.cuda.device_count() != 1:
                raise ValueError("Select one GPU explicitly with CUDA_VISIBLE_DEVICES")
            if not torch.cuda.is_available():
                raise RuntimeError("CUDA unavailable")
        self.torch, self.device = torch, device
        self.tokenizer = AutoTokenizer.from_pretrained(base_model, local_files_only=True)
        self.tokenizer.pad_token = self.tokenizer.pad_token or self.tokenizer.eos_token
        dtype = torch.bfloat16 if device.startswith("cuda") else torch.float32
        model = AutoModelForCausalLM.from_pretrained(base_model, torch_dtype=dtype, local_files_only=True)
        self.model = PeftModel.from_pretrained(model, adapter, local_files_only=True).to(device).eval()

    def __call__(self, value, *, budget, constrained, recovery):
        from transformers import LogitsProcessor, LogitsProcessorList
        from .scdg.recovery_fsm import RecoveryFSM
        tok = self.tokenizer
        encoded = tok.apply_chat_template(pidg_messages(value, recovery), tokenize=True,
                                          add_generation_prompt=True, return_tensors="pt").to(self.device)
        prefix_length = encoded.shape[1]
        kwargs = {}
        if constrained:
            fsm = RecoveryFSM(lambda text: tok.encode(text, add_special_tokens=False), value["schema"],
                              value["question"], max_tokens=budget, eos=tok.eos_token_id)

            class SchemaMask(LogitsProcessor):
                def __call__(self, input_ids, scores):
                    allowed = fsm.allowed(input_ids[0, prefix_length:].tolist())
                    masked = scores.new_full(scores.shape, float("-inf"))
                    masked[:, allowed] = scores[:, allowed]
                    return masked
            kwargs["logits_processor"] = LogitsProcessorList([SchemaMask()])
        with self.torch.inference_mode():
            output = self.model.generate(input_ids=encoded, attention_mask=self.torch.ones_like(encoded),
                                         max_new_tokens=budget, do_sample=False,
                                         pad_token_id=tok.pad_token_id, eos_token_id=tok.eos_token_id, **kwargs)
        ids = output[0, prefix_length:].tolist()
        eos = bool(ids and ids[-1] == tok.eos_token_id)
        return {"text": tok.decode(ids, skip_special_tokens=True), "generation": {
            "finish_reason": "eos" if eos else "length", "generated_tokens": len(ids) - int(eos),
            "max_new_tokens": budget, "schema_fsm": constrained}}
