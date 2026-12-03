"""Chat assistant API (ARCH-201). The assistant only proposes: a message never saves a design. Applying a
proposal is the existing POST /options/{id}/edits with the proposal's `op` (no second apply path).

Scoping is the option detail route's (routers.projects._option). Any role that can read the option may ask;
only roles that may create briefs (the edits routes' rule) get proposals they can apply."""

import logging
import uuid

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, field_validator
from sqlalchemy.orm import Session

from archmind.assistant import service
from archmind.assistant.providers import ProviderUnavailable, get_provider
from archmind.assistant.tools import ToolContext
from archmind.db import get_db
from archmind.events import record
from archmind.models import Brief, DesignOption
from archmind.rates import option_rates
from archmind.routers.projects import _option
from archmind.security import Principal, current

router = APIRouter(prefix="/api/v1", tags=["assistant"])
log = logging.getLogger(__name__)


class ProviderInfo(BaseModel):
    name: str
    label: str
    unavailable: str | None = None  # why it cannot answer, in plain words


class AssistantState(BaseModel):
    provider: ProviderInfo
    can_edit: bool  # may this role apply a proposal
    messages: list[service.MessageOut]
    examples: list[str]
    max_chars: int


class MessageIn(BaseModel):
    text: str

    @field_validator("text")
    @classmethod
    def _text(cls, v: str) -> str:
        v = v.strip()
        if not v:
            raise ValueError("write a message")
        if len(v) > service.MAX_CHARS:
            raise ValueError(f"a message can be at most {service.MAX_CHARS} characters")
        return v


class Answer(BaseModel):
    user: service.MessageOut
    assistant: service.MessageOut
    can_edit: bool


def _provider_info() -> ProviderInfo:
    try:
        pv = get_provider()
    except ProviderUnavailable as e:
        return ProviderInfo(name="unknown", label="Assistant not available", unavailable=str(e))
    return ProviderInfo(name=pv.name, label=pv.label, unavailable=pv.available())


@router.get("/options/{option_id}/assistant", response_model=AssistantState)
def get_assistant(
    option_id: uuid.UUID, p: Principal = Depends(current), db: Session = Depends(get_db)
) -> AssistantState:
    o, _, _ = _option(db, p, option_id)
    return AssistantState(
        provider=_provider_info(),
        can_edit=p.can("create_brief"),
        messages=[service.to_out(m) for m in service.history(db, o)],
        examples=service.EXAMPLES,
        max_chars=service.MAX_CHARS,
    )


@router.post("/options/{option_id}/assistant/messages", response_model=Answer)
def post_message(
    option_id: uuid.UUID, body: MessageIn, p: Principal = Depends(current), db: Session = Depends(get_db)
) -> Answer:
    o, layout, brief = _option(db, p, option_id)
    if service.too_many(db, p):
        raise HTTPException(429, "You are sending messages too fast. Wait a minute and try again.")
    try:
        provider = get_provider()
    except ProviderUnavailable as e:
        raise HTTPException(503, str(e)) from e
    why = provider.available()
    if why:
        raise HTTPException(503, why)
    parent = db.get(DesignOption, o.parent_option_id) if o.parent_option_id else None
    ctx = ToolContext(db=db, option=o, layout=layout, brief=brief, rates=option_rates(db, o), parent=parent)
    try:
        mine, theirs = service.turn(db, p, ctx, provider, body.text)
    except ProviderUnavailable as e:
        db.rollback()
        raise HTTPException(502, str(e)) from e
    record(db, p, "assistant_asked", db.get(Brief, o.brief_id).project_id)  # type: ignore[union-attr]
    db.commit()
    return Answer(user=service.to_out(mine), assistant=service.to_out(theirs), can_edit=p.can("create_brief"))
