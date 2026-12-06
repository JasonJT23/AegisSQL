
from __future__ import annotations
import json
from dataclasses import dataclass

OPS = {"SELECT", "UPDATE", "DELETE", "INSERT"}


@dataclass(frozen=True)
class Policy:
    perms: frozenset[tuple[str, str, str]]

    @classmethod
    def from_tuples(cls, items) -> "Policy":
        perms = set()
        for t, c, o in items:
            o = o.upper()
            if o not in OPS:
                raise ValueError(f"unknown op: {o}")
            perms.add((str(t), str(c), o))
        return cls(frozenset(perms))

    @classmethod
    def from_json(cls, s: str) -> "Policy":
        data = json.loads(s)
        if isinstance(data, dict):
            data = data.get("perms", data.get("permissions", []))
        return cls.from_tuples(tuple(item) for item in data)

    def to_json(self) -> str:
        return json.dumps(sorted(self.perms), ensure_ascii=False)

    def contains(self, perm: tuple[str, str, str]) -> bool:
        t, c, o = perm
        o = o.upper()
        if (t, c, o) in self.perms:
            return True
        if c != "*" and (t, "*", o) in self.perms:
            return True
        return False

    def contains_all(self, perms) -> bool:
        return all(self.contains(p) for p in perms)

    def diff(self, perms) -> set[tuple[str, str, str]]:
        return {p for p in perms if not self.contains(p)}

    def __len__(self):
        return len(self.perms)

    def __iter__(self):
        return iter(self.perms)
