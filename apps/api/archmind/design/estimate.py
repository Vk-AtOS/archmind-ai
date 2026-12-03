"""Cost estimator (ARCH-152) and rate tables (ARCH-153). Indicative only, never a contractual quote."""

import csv
import io
import unicodedata
from functools import cache
from pathlib import Path

from pydantic import BaseModel, Field

from archmind.design.quantities import Quantities

RATE_DIR = Path(__file__).parent / "rates"


class Rate(BaseModel):
    item_id: str
    description: str
    unit: str
    rate: float = Field(gt=0, le=1e8, allow_inf_nan=False)
    currency: str


class RateTable(BaseModel):
    id: str
    city: str
    currency: str
    status: str  # sample | partner-supplied | verified
    source: str
    rates: list[Rate]
    label: str = ""  # readable name; the id is what gets recorded


class EstimateLine(BaseModel):
    item_id: str
    description: str
    qty: float
    unit: str
    rate: float
    amount: float


class Estimate(BaseModel):
    option_id: str
    rate_table: str
    rate_label: str
    rate_status: str
    currency: str
    lines: list[EstimateLine]
    total: float
    warnings: list[str]
    label: str = "Indicative estimate - not a quotation"
    exclusions: list[str] = [
        "foundations and site work",
        "plumbing, electrical and other services",
        "finishes beyond flooring and plaster",
        "taxes, fees and contractor margin",
    ]


@cache
def load_rates(table_id: str) -> RateTable:
    if not table_id.replace("-", "").isalnum():
        raise ValueError(f"invalid rate table id: {table_id!r}")
    path = RATE_DIR / f"{table_id}.csv"
    if not path.is_file():
        raise ValueError(f"unknown rate table: {table_id}")
    lines = path.read_text().splitlines()
    meta = dict(x.split("=", 1) for x in lines[0].lstrip("# ").split(";"))
    rows = list(csv.DictReader(lines[1:]))
    rates = [Rate(**r) for r in rows]  # type: ignore[arg-type]
    if {r.currency for r in rates} != {meta["currency"]}:
        raise ValueError(f"rate table {table_id} mixes currencies")
    return RateTable(
        id=table_id,
        city=meta["city"],
        currency=meta["currency"],
        status=meta["status"],
        source=meta["source"],
        rates=rates,
    )


SAMPLE_TABLE = "sample-inr-v1"
# Still usable, so projects and recorded costs that use it keep the same prices (ARCH-174).
OLDER_TABLES = ("sample-inr-v0",)
BUILT_IN_TABLES = (SAMPLE_TABLE, *OLDER_TABLES)
COLUMNS = ["item_id", "description", "unit", "rate"]


def safe_text(text: str) -> str:
    """Trimmed text that no spreadsheet can run as a formula (ARCH-170). The CSV export makes cells
    safe as well; this keeps such text from being stored in the first place."""
    text = text.strip(" ")
    if any(c == ";" or unicodedata.category(c) in ("Cc", "Zl", "Zp") for c in text):
        raise ValueError("must not contain semicolons, tabs, line breaks or control characters")
    # NFKC turns full-width symbols into the plain ones some spreadsheets read them as.
    if unicodedata.normalize("NFKC", text).lstrip(" \"'")[:1] in ("=", "+", "-", "@"):
        raise ValueError("must not start with = + - @")
    return text


def parse_rates(text: str, currency: str) -> list[Rate]:
    """Rates from an uploaded CSV. It must price exactly the items the estimate uses, in the same
    units: a missing item would make every estimate too low without anyone noticing."""
    need = {r.item_id: r.unit for r in load_rates(SAMPLE_TABLE).rates}
    reader = csv.DictReader(io.StringIO(text.lstrip("\ufeff").strip()))
    if reader.fieldnames != COLUMNS:
        raise ValueError(f"the first line must be: {','.join(COLUMNS)}")
    out: dict[str, Rate] = {}
    for n, row in enumerate(reader, start=2):
        if None in row or None in row.values():
            raise ValueError(f"line {n}: expected {len(COLUMNS)} columns")
        item, unit, desc = row["item_id"].strip(), row["unit"].strip(), row["description"]
        if item not in need:
            raise ValueError(f"line {n}: unknown item {item[:40]!r}")
        if item in out:
            raise ValueError(f"line {n}: {item} appears twice")
        if unit != need[item]:
            raise ValueError(f"line {n}: {item} must be priced per {need[item]}")
        try:
            desc = safe_text(desc)
        except ValueError as e:
            raise ValueError(f"line {n}: description {e}") from None
        if not 1 <= len(desc) <= 200:
            raise ValueError(f"line {n}: description must be 1 to 200 characters")
        try:
            rate = float(row["rate"])
            out[item] = Rate(item_id=item, description=desc, unit=unit, rate=rate, currency=currency)
        except ValueError:
            raise ValueError(f"line {n}: rate must be a plain number above 0") from None
    missing = [i for i in need if i not in out]
    if missing:
        raise ValueError(f"missing items: {', '.join(missing)}")
    return [out[i] for i in need]


def estimate(q: Quantities, table: RateTable) -> Estimate:
    out: list[EstimateLine] = []
    warnings: list[str] = []
    for r in table.rates:
        line = next((x for x in q.lines if x.item_id == r.item_id), None)
        if line is None:
            warnings.append(f"no quantity for rate item {r.item_id}")
            continue
        if line.unit != r.unit:
            raise ValueError(f"unit mismatch for {r.item_id}: quantity in {line.unit}, rate per {r.unit}")
        out.append(
            EstimateLine(
                item_id=r.item_id,
                description=r.description,
                qty=line.qty,
                unit=r.unit,
                rate=r.rate,
                amount=round(line.qty * r.rate, 2),
            )
        )
    if any(r.item_id == "window_count" for r in table.rates):
        warnings.append(
            "windows are priced each, whatever their size, so this total may be too low; use newer rates"
        )
    if table.status != "verified":
        warnings.append(f"rates are {table.status}: {table.source}")
    return Estimate(
        option_id=q.option_id,
        rate_table=table.id,
        rate_label=table.label or table.id,
        rate_status=table.status,
        currency=table.currency,
        lines=out,
        total=round(sum(x.amount for x in out), 2),
        warnings=warnings,
    )
