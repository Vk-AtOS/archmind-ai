"""Deleting a project and its data, and finding projects past the retention period (ARCH-94).

Policy and limits are in docs/data-export.md. The organisation's own rate tables are not project data
and are kept; audit events are append-only and survive, holding ids and counts only.
"""

import uuid
from dataclasses import dataclass
from datetime import datetime, timedelta
from typing import Any

from sqlalchemy import delete, func, or_, select
from sqlalchemy.orm import Session

from archmind.db import utcnow
from archmind.models import (
    ActualCost,
    AssistantMessage,
    Brief,
    DesignOption,
    IdempotencyKey,
    LayoutRating,
    OptionInterior,
    PilotFeedback,
    Project,
    UsageEvent,
)
from archmind.security import audit


@dataclass(frozen=True)
class Footprint:
    """What a project holds, as counts. Safe to print and to audit: no names, no content."""

    briefs: int
    options: int
    ratings: int
    actual_costs: int
    interiors: int
    files: int = 0
    feedback: int = 0  # pilot feedback about the project or one of its options (ARCH-109)
    usage_events: int = 0
    idempotency_keys: int = 0  # stored responses of Idempotency-Key requests (ARCH-195)
    assistant_messages: int = 0  # chat sidebar messages on the project's options (ARCH-201)

    def as_meta(self) -> dict[str, int]:
        return {
            "briefs": self.briefs,
            "options": self.options,
            "ratings": self.ratings,
            "actual_costs": self.actual_costs,
            "interiors": self.interiors,
            "files": self.files,
            "feedback": self.feedback,
            "usage_events": self.usage_events,
            "idempotency_keys": self.idempotency_keys,
            "assistant_messages": self.assistant_messages,
        }


def _option_ids(db: Session, project_id: uuid.UUID) -> list[uuid.UUID]:
    brief_ids = select(Brief.id).where(Brief.project_id == project_id)
    return list(db.scalars(select(DesignOption.id).where(DesignOption.brief_id.in_(brief_ids))))


def _count(db: Session, model: type, column: Any, ids: list[uuid.UUID]) -> int:
    if not ids:
        return 0
    return db.scalar(select(func.count()).select_from(model).where(column.in_(ids))) or 0


def _feedback_of(project_id: uuid.UUID, opts: list[uuid.UUID]) -> Any:
    """Feedback tied to the project, or to one of its options."""
    return or_(PilotFeedback.project_id == project_id, PilotFeedback.option_id.in_(opts))


def footprint(db: Session, project_id: uuid.UUID) -> Footprint:
    opts = _option_ids(db, project_id)
    briefs = db.scalar(select(func.count()).select_from(Brief).where(Brief.project_id == project_id)) or 0
    return Footprint(
        briefs=briefs,
        options=len(opts),
        ratings=_count(db, LayoutRating, LayoutRating.option_id, opts),
        actual_costs=_count(db, ActualCost, ActualCost.option_id, opts),
        interiors=_count(db, OptionInterior, OptionInterior.option_id, opts),
        files=len(stored_files(project_id)),
        feedback=db.scalar(
            select(func.count()).select_from(PilotFeedback).where(_feedback_of(project_id, opts))
        )
        or 0,
        usage_events=db.scalar(
            select(func.count()).select_from(UsageEvent).where(UsageEvent.project_id == project_id)
        )
        or 0,
        idempotency_keys=db.scalar(
            select(func.count()).select_from(IdempotencyKey).where(IdempotencyKey.project_id == project_id)
        )
        or 0,
        assistant_messages=_count(db, AssistantMessage, AssistantMessage.option_id, opts),
    )


def stored_files(project_id: uuid.UUID) -> list[str]:
    """Object-storage keys held for the project. The API stores no files today (models and drawings
    are generated on request), so this is empty; list them here when uploads exist, and
    delete_stored_files removes them."""
    return []


def delete_stored_files(project_id: uuid.UUID) -> int:
    return len(stored_files(project_id))


def delete_project(
    db: Session, pr: Project, actor_id: uuid.UUID | None, reason: str = "admin_request"
) -> Footprint:
    """Remove the project, its briefs, options and everything hanging off them (including pilot feedback and
    usage events and stored idempotent responses), and any stored files.
    One transaction with the audit event; the caller commits.
    The audit event counts the removed pilot feedback, usage events and idempotency keys,
    nothing else about them."""
    fp = footprint(db, pr.id)
    opts = _option_ids(db, pr.id)
    # Pilot rows reference the project and its options by foreign key (ARCH-109): remove them first, in
    # this transaction, so the project and option deletes below cannot fail on them.
    db.execute(delete(PilotFeedback).where(_feedback_of(pr.id, opts)))
    db.execute(delete(UsageEvent).where(UsageEvent.project_id == pr.id))
    # Stored Idempotency-Key responses hold the project's name, location and brief (ARCH-195).
    db.execute(delete(IdempotencyKey).where(IdempotencyKey.project_id == pr.id))
    if opts:
        for model in (OptionInterior, LayoutRating, ActualCost, AssistantMessage):
            db.execute(delete(model).where(model.option_id.in_(opts)))
        db.execute(delete(DesignOption).where(DesignOption.id.in_(opts)))
    db.execute(delete(Brief).where(Brief.project_id == pr.id))
    delete_stored_files(pr.id)
    org_id, pid = pr.org_id, pr.id
    db.delete(pr)
    # Ids and counts only: no name, location or content, so the event can stay for ever.
    audit(db, "project.delete", org_id, actor_id, str(pid), reason=reason, **fp.as_meta())
    db.flush()
    return fp


def last_activity(db: Session, pr: Project) -> datetime:
    """Newest of: project creation, a brief, an edit, a rating, an actual cost or an interior save."""
    opts = _option_ids(db, pr.id)
    stamps: list[datetime | None] = [pr.created_at]
    stamps.append(db.scalar(select(func.max(Brief.created_at)).where(Brief.project_id == pr.id)))
    if opts:
        for col, ids in (
            (LayoutRating.at, LayoutRating.option_id),
            (ActualCost.at, ActualCost.option_id),
            (OptionInterior.updated_at, OptionInterior.option_id),
        ):
            stamps.append(db.scalar(select(func.max(col)).where(ids.in_(opts))))
        # An edit adds a revision (ARCH-200). Generated options carry their brief's time already.
        stamps.append(
            db.scalar(
                select(func.max(DesignOption.created_at)).where(
                    DesignOption.id.in_(opts), DesignOption.parent_option_id.is_not(None)
                )
            )
        )
    return max(s for s in stamps if s is not None)


def due_projects(db: Session, days: int) -> list[tuple[Project, datetime]]:
    """Projects whose last activity is more than `days` days old. days <= 0 means keep everything."""
    if days <= 0:
        return []
    cutoff = utcnow().replace(tzinfo=None) - timedelta(days=days)  # columns hold naive UTC
    due = []
    for pr in db.scalars(select(Project).order_by(Project.created_at)):
        last = last_activity(db, pr).replace(tzinfo=None)
        if last < cutoff:
            due.append((pr, last))
    return due
