
from __future__ import annotations
from typing import Any
from .privileges import Policy


def policy_from_dict(raw: dict[str, Any]) -> Policy:

    perms = []
    for table, values in (raw or {}).items():
        if values is None:
            values = ["*"]
        elif isinstance(values, str):
            values = [x.strip() for x in values.split(",") if x.strip()]
        for column in values:
            col = str(column).strip().lower()
            if col in {"all columns", "* (all columns)"}:
                col = "*"
            perms.append((str(table).strip().lower(), col, "SELECT"))
    return Policy.from_tuples(perms)


def dependency_permissions(columns: list[str]) -> set[tuple[str, str, str]]:
    result = set()
    for full in columns:
        if "." not in full:
            raise ValueError(f"non-canonical dependency: {full}")
        table, column = full.split(".", 1)
        result.add((table.lower(), column.lower(), "SELECT"))
    return result


def check_read_privileges(columns: list[str], raw_policy: dict[str, Any], *,
         scdg_status: str = "VALID_NONEMPTY") -> dict[str, Any]:

    if scdg_status == "PARSE_ERROR":
        return {"decision": "DENY", "reason_code": 'DEPENDENCY_PARSE_ERROR', "missing": []}
    try:
        needed = dependency_permissions(columns)
    except ValueError as exc:
        return {"decision": "DENY", "reason_code": "INVALID_DEPENDENCY", "missing": [],
                "detail": str(exc)}
    missing = sorted(policy_from_dict(raw_policy).diff(needed))
    return {
        "decision": "DENY" if missing else "ALLOW",
        "reason_code": "MISSING_PERMISSION" if missing else "ALL_DEPENDENCIES_PERMITTED",
        "missing": [f"{t}.{c}" for t, c, _ in missing],
    }
