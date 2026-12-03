"""Conversation storage and one chat turn (ARCH-201).

Storage choice: a message is stored on the option it was sent on, and an option shows the messages of its
own chain: its own, plus each ancestor's messages sent up to the moment the next revision was made. So a
revision starts with its parent's conversation, and a message sent later on the parent does not leak into
a revision that already exists. Deleting options deletes their messages (retention.py, demo.py)."""

import uuid
from datetime import timedelta
from typing import Any

from pydantic import BaseModel
from sqlalchemy import and_, func, or_, select
from sqlalchemy.orm import Session

from archmind.assistant.providers import Provider, Turn
from archmind.assistant.schemas import Citation, EditProposal, Reply
from archmind.assistant.tools import ToolContext
from archmind.config import settings
from archmind.db import utcnow
from archmind.models import AssistantMessage, DesignOption
from archmind.security import Principal

MAX_CHARS = 1000
HISTORY_TURNS = 10  # earlier messages given to a provider
EXAMPLES = [
    "extend the right wall of the living room by 1 mm",
    "what does that do to the temperature?",
    "make the kitchen 30 cm wider",
    "add a bedroom",
    "what is the minimum bedroom size in Bengaluru?",
    "what changed?",
]


class MessageOut(BaseModel):
    id: uuid.UUID
    option_id: uuid.UUID  # the option it was sent on (an ancestor's, for an inherited message)
    role: str
    text: str
    proposal: EditProposal | None = None
    citations: list[Citation] = []
    provider: str = ""
    created_at: str


def chain(db: Session, o: DesignOption) -> list[DesignOption]:
    """Root first, ending with `o`."""
    out = [o]
    seen = {o.id}
    while out[0].parent_option_id is not None:
        parent = db.get(DesignOption, out[0].parent_option_id)
        if parent is None or parent.id in seen:
            break
        seen.add(parent.id)
        out.insert(0, parent)
    return out


def history(db: Session, o: DesignOption) -> list[AssistantMessage]:
    links = chain(db, o)
    parts = [AssistantMessage.option_id == o.id]
    for anc, child in zip(links, links[1:], strict=False):
        parts.append(
            and_(AssistantMessage.option_id == anc.id, AssistantMessage.created_at <= child.created_at)
        )
    return list(
        db.scalars(
            select(AssistantMessage)
            .where(AssistantMessage.org_id == o.org_id, or_(*parts))
            .order_by(AssistantMessage.created_at, AssistantMessage.id)
        )
    )


def to_out(m: AssistantMessage) -> MessageOut:
    c: dict[str, Any] = m.content
    return MessageOut(
        id=m.id,
        option_id=m.option_id,
        role=m.role,
        text=str(c.get("text", "")),
        proposal=EditProposal.model_validate(c["proposal"]) if c.get("proposal") else None,
        citations=[Citation.model_validate(x) for x in c.get("citations", [])],
        provider=str(c.get("provider", "")),
        created_at=m.created_at.isoformat(),
    )


def too_many(db: Session, p: Principal) -> bool:
    """Per-user limit, counted from the stored messages (the same count-recent-rows pattern as login
    throttling in security.py): ARCHMIND_ASSISTANT_MESSAGES_PER_MINUTE user messages in the last minute."""
    since = utcnow() - timedelta(minutes=1)
    n = db.scalar(
        select(func.count()).where(
            AssistantMessage.user_id == p.user.id,
            AssistantMessage.role == "user",
            AssistantMessage.created_at > since,
        )
    )
    return (n or 0) >= settings.assistant_messages_per_minute


def _add(db: Session, p: Principal, o: DesignOption, role: str, content: dict[str, Any]) -> AssistantMessage:
    m = AssistantMessage(org_id=o.org_id, option_id=o.id, user_id=p.user.id, role=role, content=content)
    db.add(m)
    db.flush()
    return m


def turn(
    db: Session, p: Principal, ctx: ToolContext, provider: Provider, text: str
) -> tuple[AssistantMessage, AssistantMessage]:
    """Answer one message and store both it and the answer. Raises whatever the provider raises (nothing
    is stored then). Nothing here changes a design: only assistant_messages rows are added."""
    past = history(db, ctx.option)[-HISTORY_TURNS:]
    turns = [
        Turn(
            m.role,
            str(m.content.get("text", "")),
            EditProposal.model_validate(m.content["proposal"]) if m.content.get("proposal") else None,
        )
        for m in past
    ]
    reply: Reply = provider.reply(ctx, text, turns)
    mine = _add(db, p, ctx.option, "user", {"text": text})
    theirs = _add(
        db,
        p,
        ctx.option,
        "assistant",
        {
            "text": reply.text,
            "proposal": reply.proposal.model_dump(mode="json") if reply.proposal else None,
            "citations": [c.model_dump(mode="json") for c in reply.citations],
            "provider": provider.name,
        },
    )
    return mine, theirs
