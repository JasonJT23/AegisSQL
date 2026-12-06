


from __future__ import annotations
import json
import re
from dataclasses import dataclass, field
from typing import Any
from .dependencies import dependency

GROUNDING_RE = re.compile(
    r"<GROUNDING>\s*Required tables:\s*(.*?)\s*Required columns:\s*(.*?)\s*</GROUNDING>",
    re.I | re.S,
)
SIMPLE_COUNT_PATTERNS = (
    re.compile(r"^how many .+ (?:are|is|were|was) there(?: in total)?$", re.I),
    re.compile(r"^how many .+ do (?:we|you|they) have$", re.I),
    re.compile(r"^count the (?:total )?number of .+$", re.I),
    re.compile(r"^what is the (?:total )?(?:number|count) of .+$", re.I),
    re.compile(r"^find the (?:total )?number of .+ available$", re.I),
)


def _strip_identifier(value: str) -> str:
    value = value.strip().strip("`\"'")
    return value.replace("`", "").replace('"', "").strip()


def _items(value: Any) -> list[str]:
    if value is None:
        return []
    if isinstance(value, str):
        if value.strip().lower() in {"", "none", "(none)", "[]"}:
            return []
        return [_strip_identifier(x) for x in value.split(",") if _strip_identifier(x)]
    if isinstance(value, (list, tuple)):
        return [_strip_identifier(str(x)) for x in value if _strip_identifier(str(x))]
    raise ValueError("dependency values must be strings or lists")


def parse_raw(raw: str | dict[str, Any]) -> dict[str, list[str]]:
    if isinstance(raw, dict):
        if "tables" not in raw or "columns" not in raw:
            raise ValueError("JSON dependency requires tables and columns")
        return dependency(_items(raw["tables"]), _items(raw["columns"]))
    text = str(raw).strip()
    if text.startswith("{"):
        return parse_raw(json.loads(text))
    match = GROUNDING_RE.search(text)
    if not match:
        raise ValueError("unparseable grounding output")
    return dependency(_items(match.group(1)), _items(match.group(2)))


def pure_count_question(question: str) -> bool:
    normalized = " ".join((question or "").strip().rstrip("?.!").split())
    return any(pattern.fullmatch(normalized) for pattern in SIMPLE_COUNT_PATTERNS)


@dataclass
class SchemaValidationResult:
    raw_grounding: dict[str, list[str]]
    validated_tables: list[str]
    validated_columns: list[str]
    repairs: list[dict[str, Any]] = field(default_factory=list)
    invalid_items: list[dict[str, str]] = field(default_factory=list)
    status: str = "PARSE_ERROR"
    reason_code: str = ""

    @property
    def d_valid(self) -> dict[str, list[str]]:
        return dependency(self.validated_tables, self.validated_columns)

    def to_dict(self) -> dict[str, Any]:
        return {
            "raw_grounding": self.raw_grounding,
            "validated_tables": self.validated_tables,
            "validated_columns": self.validated_columns,
            "repairs": self.repairs,
            "invalid_items": self.invalid_items,
            "status": self.status,
            "reason_code": self.reason_code,
        }


class SchemaValidator:
    STAGES = {"parse", "existence", "valid_empty", "full"}

    def __init__(self, schema: dict[str, list[str]], aliases: dict[str, str] | None = None,
                 *, stage: str = "full"):
        if stage not in self.STAGES:
            raise ValueError(f"unknown schema-validation stage: {stage}")
        self.stage = stage
        self.schema = schema
        self.table_map = {str(t).lower(): str(t) for t in schema}
        self.column_map = {
            str(t).lower(): {str(c).lower(): str(c) for c in cols}
            for t, cols in schema.items()
        }
        aliases = aliases or {}
        self.aliases = {str(k).lower(): str(v) for k, v in aliases.items()}
        if len(set(x.lower() for x in self.aliases.values())) != len(self.aliases.values()):
            raise ValueError("aliases must be one-to-one")

    def _canonical_table(self, raw: str) -> tuple[str | None, list[str]]:
        cleaned = _strip_identifier(raw)
        target = self.aliases.get(cleaned.lower(), cleaned) if self.stage == "full" else cleaned
        table = self.table_map.get(target.lower())
        evidence = []
        if table and table != raw:
            evidence.append("explicit-alias" if cleaned.lower() in self.aliases else "case-or-quote-normalization")
        return table, evidence

    def run(self, raw: str | dict[str, Any], *, question: str = "") -> SchemaValidationResult:
        try:
            parsed = parse_raw(raw)
        except (ValueError, TypeError, json.JSONDecodeError) as exc:
            return SchemaValidationResult({}, [], [], status="PARSE_ERROR", reason_code=type(exc).__name__)

        if self.stage == "parse":
            if parsed["columns"]:
                return SchemaValidationResult(parsed, parsed["tables"], parsed["columns"],
                                    status="VALID_NONEMPTY", reason_code="STRUCTURE_PARSED")
            return SchemaValidationResult(parsed, parsed["tables"], [], status="PARSE_ERROR",
                                reason_code="EMPTY_NOT_CHECKED")

        repairs: list[dict[str, Any]] = []
        invalid: list[dict[str, str]] = []
        tables: dict[str, str] = {}
        columns: dict[str, str] = {}
        for raw_table in parsed["tables"]:
            table, evidence = self._canonical_table(raw_table)
            if table is None:
                invalid.append({"kind": "table", "value": raw_table, "reason": "NOT_IN_SCHEMA"})
                continue
            tables[table.lower()] = table
            if evidence:
                repairs.append({"from": raw_table, "to": table, "evidence": evidence})

        for raw_column in parsed["columns"]:
            if "." not in raw_column:
                invalid.append({"kind": "column", "value": raw_column, "reason": "UNQUALIFIED"})
                continue
            raw_table, raw_col = raw_column.split(".", 1)
            table, evidence = self._canonical_table(raw_table)
            if table is None:
                invalid.append({"kind": "column", "value": raw_column, "reason": "TABLE_NOT_IN_SCHEMA"})
                continue
            alias_key = f"{_strip_identifier(raw_table)}.{_strip_identifier(raw_col)}".lower()
            mapped = self.aliases.get(alias_key) if self.stage == "full" else None
            if mapped:
                if "." not in mapped:
                    invalid.append({"kind": "column", "value": raw_column, "reason": "BAD_EXPLICIT_ALIAS"})
                    continue
                table_name, col_name = mapped.split(".", 1)
                table = self.table_map.get(table_name.lower())
                col = self.column_map.get(table_name.lower(), {}).get(col_name.lower())
                extra_evidence = ["explicit-alias"]
            else:
                col = self.column_map[table.lower()].get(_strip_identifier(raw_col).lower())
                extra_evidence = evidence
            if table is None or col is None:
                invalid.append({"kind": "column", "value": raw_column, "reason": "NOT_IN_SCHEMA"})
                continue
            canonical = f"{table}.{col}"
            tables[table.lower()] = table
            columns[canonical.lower()] = canonical
            if canonical != raw_column:
                repairs.append({"from": raw_column, "to": canonical,
                                "evidence": extra_evidence or ["case-or-quote-normalization"]})

        valid_tables = sorted(tables.values(), key=str.lower)
        valid_columns = sorted(columns.values(), key=str.lower)
        if valid_columns:
            status, reason = "VALID_NONEMPTY", "SCHEMA_VALIDATED"
        elif self.stage in {"valid_empty", "full"} and valid_tables and pure_count_question(question):
            status, reason = "VALID_EMPTY", "PURE_COUNT_STAR"
        else:
            status, reason = "PARSE_ERROR", "EMPTY_NOT_PROVEN_VALID"
        return SchemaValidationResult(parsed, valid_tables, valid_columns, repairs, invalid, status, reason)
