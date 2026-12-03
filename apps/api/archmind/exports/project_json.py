"""Canonical JSON export of one project (ARCH-88).

Deterministic: keys are sorted, nothing in it depends on the time of export, and lists have a fixed
order, so the same stored project always gives the same bytes. `content_sha256` is the SHA-256 of the
compact canonical form of `content`. Documented in docs/data-export.md; the schema is
project-export.schema.json next to this file.
"""

import hashlib
import json
from pathlib import Path
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from archmind.design.brief import DesignBrief
from archmind.design.checks import run_checks
from archmind.design.estimate import RateTable, estimate
from archmind.design.layout import LayoutOption
from archmind.design.quantities import compute
from archmind.design.rules import load_pack
from archmind.design.summary import check_summary, pack_status
from archmind.models import Brief, DesignOption, Project
from archmind.rates import project_rates

SCHEMA_VERSION = "1.0"
FORMAT = "archmind-project-export"
SCHEMA_PATH = Path(__file__).with_name("project-export.schema.json")
# Every number in the export is in these units; lines in quantities and estimate also carry their own.
UNITS = {"length": "m", "area": "m2", "volume": "m3"}


def canonical(obj: Any, *, indent: int | None = None) -> str:
    """Stable text for hashing and download: sorted keys, no NaN, no locale or time dependence."""
    seps = (",", ":") if indent is None else (",", ": ")
    return json.dumps(
        obj, sort_keys=True, separators=seps, ensure_ascii=False, allow_nan=False, indent=indent
    )


def sha256(data: bytes | str) -> str:
    return hashlib.sha256(data.encode() if isinstance(data, str) else data).hexdigest()


def _option(o: DesignOption, brief: DesignBrief, rates: RateTable) -> dict[str, Any]:
    layout = LayoutOption.model_validate(o.layout)
    q = compute(layout)
    checks = run_checks(layout, brief, load_pack(brief.rule_pack))
    summary = check_summary(
        load_pack(brief.rule_pack),
        sum(c.result == "fail" for c in checks),
        sum(c.result == "unknown" for c in checks),
    )
    return {
        "id": str(o.id),
        "label": o.label,
        "score": o.score,
        "generator_version": o.generator_version,
        "layout": layout.model_dump(mode="json"),
        # pass / fail / unknown exactly as the check engine returned them; unknown is never turned into pass
        "checks": [c.model_dump(mode="json") for c in checks],
        # headline for the checks: neutral wording while the pack is provisional (ARCH-193)
        "summary": {"tone": summary.tone, "text": summary.text},
        "quantities": q.model_dump(mode="json"),
        "estimate": estimate(q, rates).model_dump(mode="json"),
    }


def build_content(db: Session, pr: Project) -> dict[str, Any]:
    pack = load_pack(pr.rule_pack)
    rates = project_rates(db, pr)
    briefs = []
    rows = db.scalars(select(Brief).where(Brief.project_id == pr.id).order_by(Brief.created_at, Brief.id))
    for b in rows:
        brief = DesignBrief.model_validate(b.data)
        opts = db.scalars(
            select(DesignOption).where(DesignOption.brief_id == b.id).order_by(DesignOption.label)
        )
        briefs.append(
            {
                "id": str(b.id),
                "brief": brief.model_dump(mode="json"),
                "options": [_option(o, brief, rates) for o in opts],
            }
        )
    return {
        "units": UNITS,
        "project": {"id": str(pr.id), "name": pr.name, "location": pr.location},
        "rule_pack": {
            "id": pack.id,
            "version": pack.version,
            "jurisdiction": pack.jurisdiction,
            "units": pack.units,
            "status": pack_status(pack),
            "status_note": pack.status_note,
        },
        "rate_table": {
            "id": rates.id,
            "label": rates.label or rates.id,
            "status": rates.status,
            "currency": rates.currency,
            "source": rates.source,
        },
        "briefs": briefs,
    }


def build_export(db: Session, pr: Project) -> dict[str, Any]:
    content = build_content(db, pr)
    return {
        "format": FORMAT,
        "schema_version": SCHEMA_VERSION,
        "content_sha256": sha256(canonical(content)),
        "content": content,
    }


def render_export(db: Session, pr: Project) -> bytes:
    """The bytes a download carries: the same project always renders to the same bytes."""
    return (canonical(build_export(db, pr), indent=2) + "\n").encode()
