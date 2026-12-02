"""CSV text that no spreadsheet runs as a formula (ARCH-170, ARCH-109). Same rules as the web export in
apps/web/src/lib/csv.ts: separators and control characters become spaces, and text that starts like a
formula gets a leading apostrophe. The check itself is the estimate's `safe_text`."""

import csv
import io
import re
from collections.abc import Iterable

from archmind.design.estimate import safe_text

_SPLITTERS = re.compile(r"[;\x00-\x1f\x7f-\x9f  ]")


def safe_cell(value: str | int | float) -> str:
    if not isinstance(value, str):
        return str(value)
    text = _SPLITTERS.sub(" ", value)
    try:
        return safe_text(text)
    except ValueError:  # starts like a formula
        return "'" + text


def to_csv(header: list[str], rows: Iterable[list[str | int | float]]) -> str:
    out = io.StringIO()
    w = csv.writer(out, quoting=csv.QUOTE_ALL, lineterminator="\n")
    w.writerow([safe_cell(h) for h in header])
    for r in rows:
        w.writerow([safe_cell(c) for c in r])
    return out.getvalue()
