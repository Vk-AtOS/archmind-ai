"""Edit engine API (ARCH-200): preview and apply typed edits, list revisions, compare options.

Scoping is the option detail route's (routers.projects._option): another organisation's option is a 404.
Whoever may create briefs may edit. Apply honours the Idempotency-Key header like POST /briefs."""

import uuid
from typing import Any

from fastapi import APIRouter, Depends, Header, HTTPException, Response
from pydantic import TypeAdapter, ValidationError
from sqlalchemy.orm import Session

from archmind import idempotency
from archmind.db import get_db
from archmind.design.edits import (
    ApplyResult,
    EditOp,
    EditPreview,
    EditRefused,
    OptionDiff,
    OptionState,
    Revisions,
    apply,
    compare,
    preview,
    revisions,
)
from archmind.design.rules import load_pack
from archmind.models import Brief
from archmind.rates import option_rates
from archmind.routers.projects import _option
from archmind.security import Principal, current

router = APIRouter(prefix="/api/v1", tags=["edits"])
_OP = TypeAdapter(EditOp)


def _parse(body: dict[str, Any]) -> EditOp:
    try:
        return _OP.validate_python(body)
    except ValidationError as e:
        raise HTTPException(
            422, e.errors(include_url=False, include_context=False, include_input=False)
        ) from e


def _refused(e: EditRefused) -> HTTPException:
    return HTTPException(422, {"code": e.code, "message": e.message})


@router.post("/options/{option_id}/edits/preview", response_model=EditPreview)
def preview_edit(
    option_id: uuid.UUID,
    body: dict[str, Any],
    p: Principal = Depends(current),
    db: Session = Depends(get_db),
) -> EditPreview:
    o, layout, brief = _option(db, p, option_id)
    p.require("create_brief")
    op = _parse(body)
    try:
        return preview(layout, brief, load_pack(brief.rule_pack), op, option_rates(db, o))
    except EditRefused as e:
        raise _refused(e) from e


@router.post("/options/{option_id}/edits", response_model=ApplyResult, status_code=201)
def apply_edit(
    option_id: uuid.UUID,
    body: dict[str, Any],
    response: Response,
    p: Principal = Depends(current),
    db: Session = Depends(get_db),
    idempotency_key: str | None = Header(default=None),
) -> ApplyResult:
    o, _, brief = _option(db, p, option_id)
    p.require("create_brief")
    op = _parse(body)
    project_id = db.get(Brief, o.brief_id).project_id  # type: ignore[union-attr]
    idem = idempotency.begin(db, p.org_id, idempotency_key, f"POST /options/{o.id}/edits", body)
    if idem and idem.first_response:
        response.headers["Idempotent-Replayed"] = "true"
        return ApplyResult.model_validate(idem.first_response)
    try:
        out = apply(db, p, o, op)
    except EditRefused as e:
        db.rollback()  # a refused edit does not use up its Idempotency-Key
        raise _refused(e) from e
    if idem:
        idem.save(db, out.model_dump(mode="json"), project_id)
    db.commit()
    return out


@router.get("/options/{option_id}/revisions", response_model=Revisions)
def get_revisions(
    option_id: uuid.UUID, p: Principal = Depends(current), db: Session = Depends(get_db)
) -> Revisions:
    o, _, _ = _option(db, p, option_id)
    return revisions(db, o)


@router.get("/options/{option_id}/compare/{other_id}", response_model=OptionDiff)
def compare_options(
    option_id: uuid.UUID, other_id: uuid.UUID, p: Principal = Depends(current), db: Session = Depends(get_db)
) -> OptionDiff:
    """What changes going from option_id to other_id. Both must be in this organisation and one project."""
    a, la, ba = _option(db, p, option_id)
    b, lb, bb = _option(db, p, other_id)
    pa, pb = db.get(Brief, a.brief_id), db.get(Brief, b.brief_id)
    assert pa is not None and pb is not None
    if pa.project_id != pb.project_id:
        raise HTTPException(
            422, {"code": "different_projects", "message": "These options belong to different projects."}
        )
    return compare(
        OptionState(layout=la, brief=ba),
        OptionState(layout=lb, brief=bb),
        load_pack(ba.rule_pack),
        option_rates(db, a),
    )
