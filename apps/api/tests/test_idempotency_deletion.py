"""Deleting a project removes its stored idempotent responses (ARCH-195)."""

import json
import uuid

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import func, select

from archmind import cli
from archmind.config import settings
from archmind.db import session_factory
from archmind.models import IdempotencyKey
from tests.test_api import BRIEF, org_admin
from tests.test_idempotency_expiry import NAME, PLACE, H, created, key
from tests.test_project_data import _age


def rows(k: str | None = None, project_id: str | None = None) -> int:
    with session_factory()() as db:
        q = select(func.count()).select_from(IdempotencyKey)
        if k:
            q = q.where(IdempotencyKey.key == k)
        if project_id:
            q = q.where(IdempotencyKey.project_id == uuid.UUID(project_id))
        return db.scalar(q) or 0


def with_brief(a: TestClient, pid: str) -> dict[str, str]:
    k = key()
    assert a.post(f"/api/v1/projects/{pid}/briefs", json=BRIEF, headers=k).status_code == 201
    return k


def test_delete_removes_the_projects_stored_responses_only(client: TestClient) -> None:
    a, _ = org_admin(client)
    other, _ = org_admin(client)
    pid, k_create = created(a)
    k_brief = with_brief(a, pid)
    keep, k_keep = created(a, "Keep")
    k_keep_brief = with_brief(a, keep)
    _, k_foreign = created(other, "Foreign")
    assert rows(project_id=pid) == 2
    r = a.request("DELETE", f"/api/v1/projects/{pid}", json={"confirm": NAME})
    assert r.status_code == 204
    assert rows(k_create[H]) == 0 and rows(k_brief[H]) == 0 and rows(project_id=pid) == 0
    for k in (k_keep, k_keep_brief, k_foreign):
        assert rows(k[H]) == 1


def test_deletion_audit_counts_keys_without_personal_data(client: TestClient) -> None:
    a, email = org_admin(client)
    pid, _ = created(a)
    with_brief(a, pid)
    assert a.request("DELETE", f"/api/v1/projects/{pid}", json={"confirm": NAME}).status_code == 204
    events = a.get("/api/v1/audit").json()
    (e,) = [x for x in events if x["action"] == "project.delete"]
    assert e["meta"]["idempotency_keys"] == 2
    text = json.dumps(events)
    assert NAME not in text and PLACE not in text and email not in text


def test_retention_delete_removes_the_projects_stored_responses(
    client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    a, _ = org_admin(client)
    old, k_old = created(a, "Old")
    k_old_brief = with_brief(a, old)
    recent, k_recent = created(a, "Recent")
    _age(old, 400)
    monkeypatch.setattr(settings, "retention_days", 365)
    assert cli.retention(delete=True) >= 1
    assert rows(k_old[H]) == 0 and rows(k_old_brief[H]) == 0
    assert rows(k_recent[H]) == 1
