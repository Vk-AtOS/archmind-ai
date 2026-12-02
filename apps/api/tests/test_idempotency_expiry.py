"""Idempotency keys expire after 24 hours and go with their project (ARCH-195)."""

import uuid
from datetime import timedelta

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import func, select, update

from archmind import cli
from archmind.db import session_factory, utcnow
from archmind.models import IdempotencyKey
from tests.test_api import org_admin

H = "Idempotency-Key"
NAME = "Expiry Villa"
PLACE = "Hidden Lane 7"


def key() -> dict[str, str]:
    return {H: "k-" + uuid.uuid4().hex}


def age(k: str, hours: float) -> None:
    """Make the stored row for key k look hours old (no sleeping)."""
    with session_factory()() as db:
        stamp = utcnow().replace(tzinfo=None) - timedelta(hours=hours)
        db.execute(update(IdempotencyKey).where(IdempotencyKey.key == k).values(created_at=stamp))
        db.commit()


def rows(k: str) -> int:
    with session_factory()() as db:
        return db.scalar(select(func.count()).select_from(IdempotencyKey).where(IdempotencyKey.key == k)) or 0


def created(a: TestClient, name: str = NAME) -> tuple[str, dict[str, str]]:
    k = key()
    r = a.post("/api/v1/projects", json={"name": name, "location": PLACE}, headers=k)
    assert r.status_code == 201
    return r.json()["id"], k


def test_key_inside_24_hours_is_still_replayed(client: TestClient) -> None:
    a, _ = org_admin(client)
    _, k = created(a)
    age(k[H], 23)
    r = a.post("/api/v1/projects", json={"name": NAME, "location": PLACE}, headers=k)
    assert r.headers["idempotent-replayed"] == "true"


def test_expired_key_is_treated_as_new_and_replaced(client: TestClient) -> None:
    a, _ = org_admin(client)
    pid, k = created(a)
    age(k[H], 25)
    r = a.post("/api/v1/projects", json={"name": NAME, "location": PLACE}, headers=k)
    assert r.status_code == 201 and "idempotent-replayed" not in r.headers
    assert r.json()["id"] != pid  # ran again: the old response was not replayed
    assert len(a.get("/api/v1/projects").json()) == 2
    assert rows(k[H]) == 1  # the expired row was removed, a fresh one stored


def test_expired_key_may_be_reused_for_a_different_request(client: TestClient) -> None:
    a, _ = org_admin(client)
    _, k = created(a)
    age(k[H], 25)
    assert a.post("/api/v1/projects", json={"name": "Other"}, headers=k).status_code == 201


def test_use_removes_the_organisations_expired_rows_only(client: TestClient) -> None:
    a, _ = org_admin(client)
    b, _ = org_admin(client)
    _, old_a = created(a)
    _, old_b = created(b)
    age(old_a[H], 30)
    age(old_b[H], 30)
    created(a, "Another")  # any keyed request of org a clears org a's expired rows
    assert rows(old_a[H]) == 0
    assert rows(old_b[H]) == 1  # another organisation is not touched


def test_purge_command_removes_all_expired_rows(
    client: TestClient, capsys: pytest.CaptureFixture[str]
) -> None:
    a, _ = org_admin(client)
    b, _ = org_admin(client)
    _, old_a = created(a)
    _, old_b = created(b)
    _, fresh = created(b, "Fresh")
    age(old_a[H], 48)
    age(old_b[H], 48)
    assert cli.purge_idempotency() >= 2
    assert rows(old_a[H]) == 0 and rows(old_b[H]) == 0 and rows(fresh[H]) == 1
    assert "expired idempotency key" in capsys.readouterr().out
