"""Pilot feedback and usage analytics (ARCH-109). Feedback: any signed-in user. Reading it, and the
event counts, is admin only and always limited to the caller's own organisation."""

import uuid
from datetime import UTC
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import Response
from pydantic import BaseModel, Field
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from archmind import __version__
from archmind.csv_safe import to_csv
from archmind.db import get_db
from archmind.events import KINDS, record
from archmind.models import Brief, DesignOption, PilotFeedback, Project, UsageEvent, User
from archmind.security import Principal, audit, current

router = APIRouter(prefix="/api/v1/pilot", tags=["pilot"])

Area = Literal["layout", "checks", "estimate", "3d_view", "other"]
WouldUse = Literal["yes", "no", "not_sure"]
EstimateClose = Literal["yes", "no", "did_not_compare"]


class FeedbackIn(BaseModel):
    project_id: uuid.UUID
    option_id: uuid.UUID | None = None
    area: Area = "other"
    would_use: WouldUse  # "Would you use this on your next project?"
    estimate_close: EstimateClose  # "Is this estimate close to your own?"
    comment: str = Field(default="", max_length=2000)


class FeedbackOut(BaseModel):
    id: uuid.UUID
    project_id: uuid.UUID
    option_id: uuid.UUID | None
    user: str
    area: str
    would_use: str
    estimate_close: str
    comment: str
    app_version: str
    at: str


class EventIn(BaseModel):
    kind: Literal["checks_viewed", "estimate_exported", "report_exported"]
    option_id: uuid.UUID


class EventCount(BaseModel):
    kind: str
    count: int


def _own_project(db: Session, p: Principal, project_id: uuid.UUID) -> Project:
    pr = db.get(Project, project_id)
    if pr is None or pr.org_id != p.org_id:  # same 404 for missing and other tenants
        raise HTTPException(404, "project not found")
    return pr


def _own_option(db: Session, p: Principal, option_id: uuid.UUID) -> tuple[DesignOption, uuid.UUID]:
    o = db.get(DesignOption, option_id)
    if o is None or o.org_id != p.org_id:
        raise HTTPException(404, "option not found")
    b = db.get(Brief, o.brief_id)
    assert b is not None
    return o, b.project_id


@router.post("/feedback", response_model=FeedbackOut, status_code=201)
def leave_feedback(
    body: FeedbackIn, p: Principal = Depends(current), db: Session = Depends(get_db)
) -> FeedbackOut:
    _own_project(db, p, body.project_id)
    if body.option_id is not None:
        _, option_project = _own_option(db, p, body.option_id)
        if option_project != body.project_id:
            raise HTTPException(422, "option does not belong to this project")
    f = PilotFeedback(
        org_id=p.org_id,
        user_id=p.user.id,
        app_version=__version__,
        **{**body.model_dump(), "comment": body.comment.strip()},
    )
    db.add(f)
    db.flush()
    audit(db, "feedback.create", p.org_id, p.user.id, str(f.id))  # the comment stays out of the audit log
    db.commit()
    return _out(f, p.user.name)


@router.post("/events", status_code=204)
def client_event(body: EventIn, p: Principal = Depends(current), db: Session = Depends(get_db)) -> None:
    """Steps only the browser can see. Server-side steps are recorded where they happen."""
    _, project_id = _own_option(db, p, body.option_id)
    record(db, p, body.kind, project_id)
    db.commit()


def _out(f: PilotFeedback, user: str) -> FeedbackOut:
    return FeedbackOut(
        id=f.id,
        project_id=f.project_id,
        option_id=f.option_id,
        user=user,
        area=f.area,
        would_use=f.would_use,
        estimate_close=f.estimate_close,
        comment=f.comment,
        app_version=f.app_version,
        # stored as naive UTC; without an explicit offset browsers and spreadsheets read it as local time
        at=(f.at if f.at.tzinfo else f.at.replace(tzinfo=UTC)).isoformat(),
    )


def _feedback(db: Session, p: Principal) -> list[FeedbackOut]:
    p.require("view_pilot")
    q = (
        select(PilotFeedback, User.name)
        .join(User, User.id == PilotFeedback.user_id)
        .where(PilotFeedback.org_id == p.org_id)
        .order_by(PilotFeedback.at.desc())
    )
    return [_out(f, name) for f, name in db.execute(q)]


def _counts(db: Session, p: Principal) -> list[EventCount]:
    p.require("view_pilot")
    q = select(UsageEvent.kind, func.count()).where(UsageEvent.org_id == p.org_id).group_by(UsageEvent.kind)
    got = {kind: n for kind, n in db.execute(q)}
    return [EventCount(kind=k, count=got.get(k, 0)) for k in KINDS]


@router.get("/feedback", response_model=list[FeedbackOut])
def list_feedback(p: Principal = Depends(current), db: Session = Depends(get_db)) -> list[FeedbackOut]:
    return _feedback(db, p)


@router.get("/event-counts", response_model=list[EventCount])
def event_counts(p: Principal = Depends(current), db: Session = Depends(get_db)) -> list[EventCount]:
    return _counts(db, p)


def _csv(name: str, text: str) -> Response:
    return Response(
        text,
        media_type="text/csv",
        headers={"content-disposition": f'attachment; filename="{name}"'},
    )


@router.get("/feedback.csv")
def feedback_csv(p: Principal = Depends(current), db: Session = Depends(get_db)) -> Response:
    rows = [
        [f.at, f.user, str(f.project_id), str(f.option_id or ""), f.area, f.would_use, f.estimate_close]
        + [f.app_version, f.comment]
        for f in _feedback(db, p)
    ]
    header = ["at", "user", "project_id", "option_id", "area", "would_use", "estimate_close"]
    return _csv("archmind-feedback.csv", to_csv(header + ["app_version", "comment"], rows))


@router.get("/event-counts.csv")
def event_counts_csv(p: Principal = Depends(current), db: Session = Depends(get_db)) -> Response:
    rows = [[str(p.org_id), c.kind, c.count] for c in _counts(db, p)]
    return _csv("archmind-event-counts.csv", to_csv(["organisation_id", "kind", "count"], rows))
