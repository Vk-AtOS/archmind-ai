"""Which rate table a project's estimates use (ARCH-153)."""

import uuid

from sqlalchemy.orm import Session

from archmind.design.estimate import BUILT_IN_TABLES, Rate, RateTable, load_rates
from archmind.models import Brief, DesignOption, OrgRateTable, Project


def to_table(t: OrgRateTable) -> RateTable:
    return RateTable(
        id=str(t.id),
        city=t.city,
        currency=t.currency,
        status="partner-supplied",
        source=t.source,
        rates=[Rate.model_validate(r) for r in t.rates],
        label=f"{t.name} ({t.city}, from {t.effective_from.isoformat()})",
    )


def find_table(db: Session, org_id: uuid.UUID, table_id: str) -> RateTable | None:
    """A built-in table, or one this organisation owns. None for anything else, other tenants included."""
    if table_id in BUILT_IN_TABLES:
        return load_rates(table_id)
    try:
        row = db.get(OrgRateTable, uuid.UUID(table_id))
    except ValueError:
        return None
    return to_table(row) if row is not None and row.org_id == org_id else None


def project_rates(db: Session, pr: Project) -> RateTable:
    table = find_table(db, pr.org_id, pr.rate_table)
    if table is None:  # never fall back to other prices without saying so
        raise RuntimeError(f"project {pr.id} uses unknown rate table {pr.rate_table}")
    return table


def option_rates(db: Session, o: DesignOption) -> RateTable:
    brief = db.get(Brief, o.brief_id)
    assert brief is not None
    pr = db.get(Project, brief.project_id)
    assert pr is not None
    return project_rates(db, pr)
