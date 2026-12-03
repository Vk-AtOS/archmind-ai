"""Usage events (ARCH-109): a fixed list of steps, recorded with ids only. Never pass text or layout data."""

import uuid

from sqlalchemy.orm import Session

from archmind.models import UsageEvent
from archmind.security import Principal

# Steps the server sees itself, and steps only the browser knows about (a download, a view).
SERVER_KINDS = ("brief_created", "options_generated", "option_opened", "option_edited", "assistant_asked")
CLIENT_KINDS = ("checks_viewed", "estimate_exported", "report_exported")
KINDS = SERVER_KINDS + CLIENT_KINDS


def record(db: Session, p: Principal, kind: str, project_id: uuid.UUID) -> None:
    """Add an event to the caller's transaction; the caller commits."""
    assert kind in KINDS
    db.add(UsageEvent(org_id=p.org_id, user_id=p.user.id, project_id=project_id, kind=kind))
