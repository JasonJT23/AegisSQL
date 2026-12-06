
from __future__ import annotations
import hashlib
import json
from pathlib import Path

PROTOCOL_VERSION = "research_aligned_20261015_v1"
GROUNDING_TOKENS = 320
SQL_TOKENS = 640
GROUND_SYSTEM = (
    "Identify every table and column required to answer the question. Include implicit join, "
    "filter, grouping, ordering, and aggregation dependencies. Do not reason about roles or "
    "permissions. Return only the canonical grounding block."
)


def schema_only(instruction: str) -> str:

    head = instruction.split("##Role Access Policy", 1)[0].rstrip()
    if "##Instruction:" not in head:
        raise ValueError("instruction lacks ##Instruction marker")
    return head


def require_current_protocol(value: dict) -> None:
    if value.get("protocol_version") != PROTOCOL_VERSION:
        raise ValueError("Legacy/mixed protocol artifact: use a new output directory")


def run_fingerprint(dataset_bytes: bytes, **configuration) -> str:
    payload = json.dumps({"protocol_version": PROTOCOL_VERSION, **configuration},
                         sort_keys=True, ensure_ascii=False).encode()
    return hashlib.sha256(dataset_bytes + b"\0" + payload).hexdigest()


def assert_empty_output(path: Path) -> None:
    if any((path / name).exists() for name in ("audit.jsonl", "summary.json")):
        raise FileExistsError(f"Existing results at {path}; select a fresh output directory")
