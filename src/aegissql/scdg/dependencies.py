
from __future__ import annotations
from typing import Iterable


def dependency(tables: Iterable[str], columns: Iterable[str]) -> dict[str, list[str]]:
    return {
        "tables": sorted({str(x) for x in tables}, key=str.lower),
        "columns": sorted({str(x) for x in columns}, key=str.lower),
    }
