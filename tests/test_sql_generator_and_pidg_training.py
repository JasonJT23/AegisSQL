import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from aegissql.sql_generator import SQLAPI
from aegissql.pidg_training import validate_encoded, train


class APIAndDataTests(unittest.TestCase):
    def test_api_never_connects_without_explicit_flag(self):
        with patch("socket.socket", side_effect=AssertionError("Unexpected network")):
            with self.assertRaises(ValueError):
                SQLAPI({})([{"role": "user", "content": "query"}])

    def test_api_core_payload_and_explicit_model(self):
        class Response:
            def raise_for_status(self): pass
            def json(self): return {"choices": [{"message": {"content": "```sql\nSELECT 1\n```"}}]}
        class Session:
            def post(self, url, **kwargs):
                self.url, self.kwargs = url, kwargs
                return Response()
        session = Session()
        messages = [{"role": "user", "content": "Return one SQL query"}]
        with patch.dict("os.environ", {"UNIT_TEST_TOKEN": "dummy-unit-test-token"}):
            backend = SQLAPI({"model": "test-model", "base_url": "http://example.invalid/v1",
                              "api_key_env": "UNIT_TEST_TOKEN"}, allow_live=True, session=session)
            self.assertEqual(backend(messages), "SELECT 1")
        self.assertEqual(session.kwargs["json"]["messages"], messages)
        self.assertEqual(session.kwargs["json"]["max_tokens"], 1024)

    def test_training_validation_never_loads_a_model(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            row = {"input_ids": [1, 2, 3], "attention_mask": [1, 1, 1], "labels": [-100, -100, 3]}
            (root / "data.jsonl").write_text(json.dumps(row) + "\n")
            config = {"data": "data.jsonl", "sources": 1, "micro_batch": 1,
                      "gradient_accumulation": 1, "epochs": 2, "optimizer_steps": 2}
            with patch("socket.socket", side_effect=AssertionError("Unexpected network")):
                result = train(config, root, execute=False)
            self.assertEqual(result["status"], "DATA_VALIDATED_NO_TRAINING")
            self.assertEqual(result["expected_updates"], 2)

    def test_no_truncation_or_empty_supervision(self):
        with self.assertRaises(ValueError):
            validate_encoded({"input_ids": [1, 2], "attention_mask": [1, 1], "labels": [-100, -100]}, 10)

    def test_window_ce_loss_and_gradients_equal_concatenated_batch(self):
        try:
            import torch
        except ImportError:
            self.skipTest("Optional torch CPU check")
        from types import SimpleNamespace
        from aegissql.pidg_sft.sft_objective import Collator, make_trainer
        torch.manual_seed(7)
        class Base:
            def __init__(self, **kwargs): self.args = SimpleNamespace(world_size=1, n_gpu=1)
        class Model(torch.nn.Module):
            def __init__(self):
                super().__init__()
                self.embedding = torch.nn.Embedding(11, 5)
                self.head = torch.nn.Linear(5, 11)
            def forward(self, input_ids, attention_mask):
                return SimpleNamespace(logits=self.head(self.embedding(input_ids)))
        model = Model()
        reference = Model()
        reference.load_state_dict(model.state_dict())
        rows = [{"input_ids": [1, 2, 3], "attention_mask": [1, 1, 1], "labels": [-100, -100, 3]},
                {"input_ids": [2, 3, 4, 5], "attention_mask": [1] * 4, "labels": [-100, 3, 4, 5]}]
        collator = Collator(0)
        trainer = make_trainer(Base)(objective="ce", coefficient=0)
        trainer._window = {"tokens": 4, "sources": 2, "micros": 2}
        loss = sum(trainer.compute_loss(model, collator([r])) for r in rows) / 2
        loss.backward()
        batch = collator(rows)
        out = reference(input_ids=batch["input_ids"], attention_mask=batch["attention_mask"])
        valid = batch["labels"][:, 1:].ne(-100)
        expected = torch.nn.functional.cross_entropy(out.logits[:, :-1][valid], batch["labels"][:, 1:][valid], reduction="mean")
        expected.backward()
        self.assertTrue(torch.allclose(loss, expected, atol=1e-6))
        for a, b in zip(model.parameters(), reference.parameters()):
            self.assertTrue(torch.allclose(a.grad, b.grad, atol=1e-6))


if __name__ == "__main__":
    unittest.main()
