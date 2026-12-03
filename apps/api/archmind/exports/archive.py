"""Everything held for one project as one zip (ARCH-94): the canonical JSON export plus generated files.

Layout: manifest.json (every file with its SHA-256), project.json, rate-table.json (only when the
project uses the organisation's own table), and per option under briefs/<brief id>/<option label>/:
model.ifc, plan-floor-<n>.svg and estimate.csv.
"""

import io
import re
import uuid
import zipfile
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from archmind.design.drawings import plan_svg
from archmind.design.estimate import Estimate, estimate
from archmind.design.ifc import build
from archmind.design.layout import LayoutOption
from archmind.design.quantities import compute
from archmind.exports.project_json import canonical, render_export, sha256
from archmind.models import Brief, DesignOption, OrgRateTable, Project
from archmind.rates import option_rates

_FORMULA = re.compile(r"^[\s\"']*[=+\-@＝＋－＠]")
_SPLIT = re.compile(r"[;\x00-\x1f\x7f-\x9f  ]")


def _cell(v: str | float) -> str:
    """Same rule as the web app's toCsv (ARCH-170): no cell can run as a spreadsheet formula."""
    if isinstance(v, int | float):
        return f'"{v}"'
    text = _SPLIT.sub(" ", v)
    if _FORMULA.match(text):
        text = "'" + text
    return '"' + text.replace('"', '""') + '"'


def estimate_csv(est: Estimate) -> str:
    lines: list[list[str | float]] = [
        [x.item_id, x.description, x.qty, x.unit, x.rate, x.amount, est.currency] for x in est.lines
    ]
    rows: list[list[str | float]] = [
        ["item", "description", "qty", "unit", "rate", "amount", "currency"],
        *lines,
        ["total", "", "", "", "", est.total, est.currency],
        ["note", est.label, "", "", "", "", ""],
        ["rates", f"Rates: {est.rate_label}", "", "", "", "", ""],
    ]
    return "\n".join(",".join(_cell(c) for c in r) for r in rows)


def _private_rate_table(db: Session, pr: Project) -> dict[str, Any] | None:
    """The organisation's own table this project prices with, never anyone else's."""
    try:
        table_id = uuid.UUID(pr.rate_table)
    except ValueError:
        return None  # built-in table: public sample data, nothing private to include
    t = db.get(OrgRateTable, table_id)
    if t is None or t.org_id != pr.org_id:
        return None
    return {
        "id": str(t.id),
        "name": t.name,
        "city": t.city,
        "currency": t.currency,
        "source": t.source,
        "effective_from": t.effective_from.isoformat(),
        "rates": t.rates,
    }


def build_archive(db: Session, pr: Project) -> bytes:
    files: dict[str, bytes] = {"project.json": render_export(db, pr)}
    table = _private_rate_table(db, pr)
    if table is not None:
        files["rate-table.json"] = (canonical(table, indent=2) + "\n").encode()
    for b in db.scalars(select(Brief).where(Brief.project_id == pr.id).order_by(Brief.created_at, Brief.id)):
        for o in db.scalars(select(DesignOption).where(DesignOption.brief_id == b.id)):
            layout = LayoutOption.model_validate(o.layout)
            base = f"briefs/{b.id}/{o.label}"
            files[f"{base}/model.ifc"] = build(layout).to_string().encode()
            for f in layout.floors:
                files[f"{base}/plan-floor-{f.level}.svg"] = plan_svg(layout, f.level).encode()
            est = estimate(compute(layout), option_rates(db, o))
            files[f"{base}/estimate.csv"] = (estimate_csv(est) + "\n").encode()
    manifest = {
        "format": "archmind-project-archive",
        "schema_version": "1.0",
        "project_id": str(pr.id),
        "files": [{"path": k, "sha256": sha256(v), "bytes": len(v)} for k, v in sorted(files.items())],
    }
    files["manifest.json"] = (canonical(manifest, indent=2) + "\n").encode()
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as z:
        for name in sorted(files):  # fixed order and timestamp: same data, same archive layout
            z.writestr(
                zipfile.ZipInfo(name, date_time=(1980, 1, 1, 0, 0, 0)), files[name], zipfile.ZIP_DEFLATED
            )
    return buf.getvalue()
