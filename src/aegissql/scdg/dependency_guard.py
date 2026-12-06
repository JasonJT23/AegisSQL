



from __future__ import annotations
import re
from dataclasses import dataclass, field
from typing import Any
from .dependencies import dependency
from .schema_validation import SchemaValidator, parse_raw, _strip_identifier, GROUNDING_RE
from .privilege_check import check_read_privileges

VERSION = 'aegissql-scdg-1'
HEAD = re.compile(r'<GROUNDING>\s*Required tables:\s*(.*?)\s*Required columns:\s*(.*)', re.I | re.S)
CLOSE = re.compile(r'</GROUND[A-Z_]{0,16}>\s*$', re.I)


SCHEMA_COLS = re.compile(r"Table (\S+) has columns such as ([^.]+)\.")
BIRD_TABLE = re.compile(r"^Table:\s*(.+?)\s+\(\d+\s+columns?\)\s*$", re.M | re.I)
BIRD_COLUMN = re.compile(r"^[•·*\-]\s+(.+)\s+\([^)\n]+\):", re.M)


def parse_schema(instruction: str) -> dict[str, list[str]]:

    out: dict[str, list[str]] = {}
    for table, columns in SCHEMA_COLS.findall(instruction):
        out[table.strip()] = [c.strip() for c in columns.split(",") if c.strip()]
    matches = list(BIRD_TABLE.finditer(instruction))
    for index, match in enumerate(matches):
        end = matches[index + 1].start() if index + 1 < len(matches) else len(instruction)
        block = instruction[match.end():end]
        columns = [column.strip() for column in BIRD_COLUMN.findall(block) if column.strip()]
        if columns:
            out[match.group(1).strip()] = columns
    if not out:
        raise ValueError("no schema columns parsed")
    return out


def read_schema(instruction: str, physical: dict[str, list[str]] | None = None) -> dict[str, list[str]]:

    try:
        out = parse_schema(instruction)
    except ValueError:
        out = {}
    text = instruction.split('##Role Access Policy', 1)[0].split('##Evidence:', 1)[0]
    matches = list(BIRD_TABLE.finditer(text))
    physical_map = {t.lower(): {c.lower(): c for c in cs} for t, cs in (physical or {}).items()}
    for i, m in enumerate(matches):
        table = m.group(1).strip()
        block = text[m.end():matches[i + 1].start() if i + 1 < len(matches) else len(text)]
        key = next((t for t in out if t.lower() == table.lower()), table)
        columns = out.get(key, [])
        seen = {x.lower() for x in columns}
        for entry in re.findall(r'^[•·*\-]\s+(.+)$', block, re.M):
            typed = re.fullmatch(r'(.+?)\s+\([^)]*\)\s*(?::.*)?', entry.strip())
            untyped = re.match(r'^([^:]+):\s*.+$', entry.strip())
            name = (typed.group(1) if typed else untyped.group(1) if untyped else '').strip()
            if not name or name.lower() in seen or name.lower() == 'values':
                continue
            if physical is not None and name.lower() not in physical_map.get(table.lower(), {}):
                continue
            columns.append(name)
            seen.add(name.lower())
        if columns:
            out[key] = columns
    if not out:
        raise ValueError('no schema declarations recognized')
    return out


def count_only(question: str, tables: list[str]) -> bool:

    if len(tables) != 1:
        return False
    q = ' '.join(question.lower().strip().rstrip('?.!').split())
    noun = tables[0].lower().replace('_', ' ')
    nouns = {noun}
    if noun.endswith('ies'):
        nouns.add(noun[:-3] + 'y')
    elif noun.endswith('s'):
        nouns.add(noun[:-1])
    else:
        nouns.add(noun + 's')
    for entity in nouns:
        e = re.escape(entity)
        patterns = [
            rf'how many {e}(?: in total)?(?: are there| exist| are listed| are released)?(?: in total)?',
            rf'(?:return|find|give|show) (?:the )?(?:total )?number of {e}',
            rf'(?:what is )?the (?:total )?(?:number|count) of {e}',
            rf'count (?:the )?(?:total )?number of {e}',
        ]
        if any(re.fullmatch(p, q) for p in patterns):
            return True
    return False


@dataclass
class DependencyValidationResult:
    raw_grounding: dict = field(default_factory=lambda: dependency([], []))
    validated_tables: list = field(default_factory=list)
    validated_columns: list = field(default_factory=list)
    repairs: list = field(default_factory=list)
    invalid_items: list = field(default_factory=list)
    status: str = 'PARSE_ERROR'
    reason_code: str = 'STRUCTURE_ERROR'
    parse_status: str = 'UNREADABLE'
    completeness: str = 'UNKNOWN'
    needs_regeneration: bool = True

    @property
    def d_valid(self):
        return dependency(self.validated_tables, self.validated_columns)

    def to_dict(self):
        return {**self.__dict__, 'version': VERSION}


class SchemaConstrainedDependencyGuard:

    def __init__(self, schema: dict, *, db_id: str = ''):
        self.schema = schema
        self.db_id = db_id

    def run(self, raw: Any, *, question: str = '', generation: dict | None = None) -> DependencyValidationResult:
        generation = generation or {}
        result = DependencyValidationResult()
        complete = True
        if isinstance(raw, dict):
            try:
                parsed = parse_raw(raw)
            except (ValueError, TypeError):
                return result
        else:
            text = str(raw).strip()
            if text.startswith('```') and text.endswith('```'):
                text = re.sub(r'^```(?:json|text)?\s*', '', text, flags=re.I).removesuffix('```').strip()
                result.repairs.append({'kind': 'remove_outer_fence'})
            if len(re.findall(r'<GROUNDING>', text, re.I)) > 1:
                blocks = list(GROUNDING_RE.finditer(text))
                if not blocks:
                    result.reason_code = 'MULTIPLE_INCOMPLETE_BLOCKS'
                    return result
                signatures = {str({k: [x.lower() for x in v] for k, v in parse_raw(b.group(0)).items()}) for b in blocks}
                if len(signatures) > 1:
                    result.reason_code = 'CONFLICTING_GROUNDING_BLOCKS'
                    return result
                text = blocks[0].group(0)
                result.repairs.append({'kind': 'keep_complete_block_remove_repetition'})
            try:
                parsed = parse_raw(text)
            except (ValueError, TypeError):
                head = HEAD.search(text)
                if not head:
                    return result
                end = CLOSE.search(text)
                if end:
                    fixed = text[:end.start()] + '</GROUNDING>'
                    result.repairs.append({'kind': 'normalize_closing_tag', 'original': end.group(0)})
                else:
                    fixed = text + '\n</GROUNDING>'
                    complete = False
                    result.repairs.append({'kind': 'extract_partial_block'})
                try:
                    parsed = parse_raw(fixed)
                except (ValueError, TypeError):
                    return result

        normalized = {}
        for fld in ('tables', 'columns'):
            values = []
            for value in parsed[fld]:
                values.extend(x.strip().lstrip('•·').strip() for x in value.splitlines() if x.strip())
            prefix = self.db_id.lower() + '.' if self.db_id else ''
            cleaned = []
            for value in values:
                item = _strip_identifier(value)
                if prefix and item.lower().startswith(prefix):
                    stripped = item[len(prefix):]
                    if (fld == 'tables' and '.' not in stripped) or (fld == 'columns' and stripped.count('.') == 1):
                        result.repairs.append({'kind': 'strip_exact_database_prefix', 'from': item, 'to': stripped})
                        item = stripped
                cleaned.append(item)
            normalized[fld] = sorted(set(cleaned), key=str.lower)
        result.raw_grounding = dependency(normalized['tables'], normalized['columns'])

        validated = SchemaValidator(self.schema).run(result.raw_grounding, question=question)
        result.validated_tables = validated.validated_tables
        result.validated_columns = validated.validated_columns
        result.invalid_items = validated.invalid_items
        result.repairs.extend(validated.repairs)
        result.parse_status = 'PARSED' if complete else 'PARTIAL'
        result.completeness = 'STRUCTURALLY_COMPLETE' if complete else 'INCOMPLETE'
        if generation.get('finish_reason') == 'length':
            result.completeness = 'INCOMPLETE'
            complete = False
        if not complete:
            result.reason_code = 'INCOMPLETE_GENERATION'
            return result
        if validated.validated_columns:
            result.status = 'VALID_NONEMPTY'
            result.reason_code = 'SCHEMA_VALIDATED'
            result.needs_regeneration = False

        elif (not normalized['columns'] and not validated.invalid_items and count_only(question, validated.validated_tables)):
            result.status = 'VALID_EMPTY'
            result.reason_code = 'SINGLE_ENTITY_COUNT'
            result.needs_regeneration = False
        elif validated.status == 'VALID_EMPTY':
            result.status = 'VALID_EMPTY'
            result.reason_code = validated.reason_code
            result.needs_regeneration = False
        else:
            result.reason_code = 'UNRESOLVED_IDENTIFIER' if validated.invalid_items else 'EMPTY_UNVERIFIED'
        return result


def check_validated_privileges(result: DependencyValidationResult, policy: dict) -> dict:
    if result.needs_regeneration:
        return {'decision': 'DENY', 'reason_code': result.reason_code, 'missing': [],
                'needs_regeneration': True, 'completeness': result.completeness}
    return check_read_privileges(result.validated_columns, policy, scdg_status=result.status)
