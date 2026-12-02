"""Idempotency-Key support for non-repeatable writes (ARCH-32).

The same key from the same organisation with the same request returns the first response; the same key
with a different request is rejected with 422. Keys are scoped per organisation and stored in the
idempotency_keys table, which has UNIQUE(org_id, key).

Races: a transaction-scoped Postgres advisory lock on (org, key) makes two concurrent requests with one
key run one after the other, so the second sees the first's committed row and replays it. The unique
constraint is the backstop: if the lock were ever bypassed, the second insert fails instead of storing a
duplicate. The row is written in the same transaction as the work, so a request either did both or
neither, and a request that fails validation does not use up its key."""

import hashlib
import json
import re
import uuid
from dataclasses import dataclass
from typing import Any

from fastapi import HTTPException
from sqlalchemy import select, text
from sqlalchemy.orm import Session

from archmind.models import IdempotencyKey

_KEY = re.compile(r"^[\x21-\x7e]{1,200}$")  # printable ASCII, no spaces


@dataclass
class Idempotent:
    org_id: uuid.UUID
    key: str
    fingerprint: str
    first_response: dict[str, Any] | None  # set when this key was already used with the same request

    def save(self, db: Session, response: dict[str, Any], status_code: int = 201) -> None:
        """Record the response; call before the commit that persists the work."""
        db.add(
            IdempotencyKey(
                org_id=self.org_id,
                key=self.key,
                request_fingerprint=self.fingerprint,
                response=response,
                status_code=status_code,
            )
        )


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
        select(IdempotencyKey).where(IdempotencyKey.org_id == org_id, IdempotencyKey.key == key)
    )
    if prior is None:
        return Idempotent(org_id, key, fingerprint, None)
    if prior.request_fingerprint != fingerprint:
        raise HTTPException(422, "Idempotency-Key was already used for a different request")
    return Idempotent(org_id, key, fingerprint, prior.response)
