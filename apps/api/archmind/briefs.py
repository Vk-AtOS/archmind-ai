"""Storing a brief and the options generated from it. One code path for the brief route and for the
change_brief edit (ARCH-200)."""

from sqlalchemy.orm import Session

from archmind.design.brief import DesignBrief
from archmind.design.layout import LayoutOption, generate
from archmind.events import record
from archmind.models import Brief, DesignOption, Project
from archmind.security import Principal, audit

NO_LAYOUT = "no layout satisfies the rules for this brief; enlarge the plot or reduce rooms"


class NoLayout(Exception):
    """Nothing generated for the brief."""


def create_brief_revision(
    db: Session, p: Principal, pr: Project, brief: DesignBrief
) -> tuple[Brief, list[tuple[DesignOption, LayoutOption]]]:
    """Generate options, store the brief (a new row: briefs are immutable) and the options, audit and
    record usage. Flushes; the caller builds its response and commits."""
    layouts = generate(brief, n=3)
    if not layouts:
        raise NoLayout(NO_LAYOUT)
    b = Brief(org_id=p.org_id, project_id=pr.id, data=brief.model_dump(), created_by=p.user.id)
    db.add(b)
    db.flush()
    rows = []
    for lo in layouts:
        o = DesignOption(
            org_id=p.org_id,
            brief_id=b.id,
            label=lo.id,
            layout=lo.model_dump(mode="json"),
            score=lo.score.total if lo.score else 0.0,
            generator_version=lo.generator_version,
        )
        db.add(o)
        rows.append((o, lo))
    db.flush()
    audit(db, "brief.create", p.org_id, p.user.id, str(b.id), options=len(rows))
    record(db, p, "brief_created", pr.id)
    record(db, p, "options_generated", pr.id)
    return b, rows
