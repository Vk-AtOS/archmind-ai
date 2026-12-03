"""Audit events for exports and report downloads (ARCH-90). Who, organisation, project, what, format,
time (the row's `at`) and a content hash. Never the content itself."""

import re
import uuid

from sqlalchemy.orm import Session

from archmind.exports.project_json import sha256
from archmind.models import Brief, DesignOption
from archmind.security import Principal, audit

HASH = re.compile(r"^[0-9a-f]{64}$")


def project_of(db: Session, o: DesignOption) -> uuid.UUID:
    b = db.get(Brief, o.brief_id)
    assert b is not None
    return b.project_id


def record_download(
    db: Session,
    p: Principal,
    action: str,
    project_id: uuid.UUID,
    target: uuid.UUID,
    fmt: str,
    *,
    data: bytes | None = None,
    digest: str | None = None,
) -> None:
    """Add the event to the session; the caller commits it together with its other changes.
    Give the delivered bytes, or the digest when the browser built the file (recorded as claimed)."""
    if digest is None:
        assert data is not None
        digest = sha256(data)
    meta: dict[str, object] = {"project_id": str(project_id), "format": fmt, "sha256": digest}
    if data is not None:
        meta["bytes"] = len(data)
    audit(db, action, p.org_id, p.user.id, str(target), **meta)
