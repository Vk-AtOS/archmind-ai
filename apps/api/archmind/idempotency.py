"""Idempotency-Key support for non-repeatable writes (ARCH-32).

The same key from the same organisation with the same request returns the first response; the same key
with a different request is rejected with 422. Keys are scoped per organisation.

Storage: ponytail: no dedicated table yet (another change owns the migrations), so each key is stored as
an append-only audit event (action "idempotency", target = key, meta = fingerprint + first response).
Lookups scan an organisation's events by action and target; a table with a unique (org_id, key) index
is the proper home (see the PR description). A transaction-scoped Postgres advisory lock serialises
two concurrent requests with one key, and the record is written in the same transaction as the work,
so a request either did both or neither."""

import hashlib
import json
import re
import uuid
from dataclasses import dataclass
from typing import Any

from fastapi import HTTPException
from sqlalchemy import select, text
from sqlalchemy.orm import Session

from archmind.models import AuditEvent
from archmind.security import audit

ACTION = "idempotency"
_KEY = re.compile(r"^[\x21-\x7e]{1,200}$")  # printable ASCII, no spaces


@dataclass
class Idempotent:
    org_id: uuid.UUID
    key: str
    fingerprint: str
    first_response: dict[str, Any] | None  # set when this key was already used with the same request

    def save(self, db: Session, actor_id: uuid.UUID, response: dict[str, Any]) -> None:
        """Record the response; call before the commit that persists the work."""
        audit(db, ACTION, self.org_id, actor_id, self.key, fingerprint=self.fingerprint, response=response)


def begin(db: Session, org_id: uuid.UUID, key: str | None, request: str, body: object) -> Idempotent | None:
    """None when the client sent no key (the write behaves as before)."""
    if key is None:
        return None
    if not _KEY.match(key):
        raise HTTPException(422, "Idempotency-Key must be 1-200 printable characters without spaces")
    canonical = json.dumps([request, body], sort_keys=True, separators=(",", ":"), default=str)
    fingerprint = hashlib.sha256(canonical.encode()).hexdigest()
    lock = hashlib.sha256(f"{org_id}:{key}".encode()).digest()[:8]
    db.execute(text("SELECT pg_advisory_xact_lock(:k)"), {"k": int.from_bytes(lock, "big", signed=True)})
    prior = db.scalar(
        select(AuditEvent).where(
            AuditEvent.org_id == org_id, AuditEvent.action == ACTION, AuditEvent.target == key
        )
    )
    if prior is None:
        return Idempotent(org_id, key, fingerprint, None)
    if prior.meta.get("fingerprint") != fingerprint:
        raise HTTPException(422, "Idempotency-Key was already used for a different request")
    return Idempotent(org_id, key, fingerprint, prior.meta["response"])
