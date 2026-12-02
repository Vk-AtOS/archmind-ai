"""Audit visibility of failed logins (ARCH-188), readiness (ARCH-189), configuration traps (ARCH-190)."""

from collections.abc import Iterator

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import Session
from test_api import org_admin

from archmind.db import get_db


def test_failed_login_is_audited_in_the_users_organisation_only(client: TestClient) -> None:
    a, email_a = org_admin(client)
    b, _ = org_admin(client)
    ghost = "nobody-here@example.com"
    c = TestClient(client.app, client=("192.0.2.50", 1))
    known = c.post("/api/v1/auth/login", json={"email": email_a, "password": "wrong-password"})
    unknown = c.post("/api/v1/auth/login", json={"email": ghost, "password": "wrong-password"})
    # The response must not reveal whether the e-mail exists.
    assert (known.status_code, known.json()) == (unknown.status_code, unknown.json())

    def failed(admin: TestClient) -> list[str]:
        return [e["target"] for e in admin.get("/api/v1/audit").json() if e["action"] == "auth.login_failed"]

    assert failed(a) == [email_a]
    assert failed(b) == []


def test_liveness_stays_up_and_readiness_is_ok_with_a_database(client: TestClient) -> None:
    assert client.get("/api/v1/health").status_code == 200
    r = client.get("/api/v1/ready")
    assert r.status_code == 200 and r.json()["status"] == "ready"


@pytest.fixture()
def database_down(client: TestClient) -> Iterator[TestClient]:
    dead = create_engine("postgresql+psycopg://x:x@127.0.0.1:1/x", connect_args={"connect_timeout": 1})

    def broken() -> Iterator[Session]:
        with Session(dead) as db:
            yield db

    client.app.dependency_overrides[get_db] = broken  # type: ignore[attr-defined]
    yield client
    client.app.dependency_overrides.pop(get_db, None)  # type: ignore[attr-defined]
    dead.dispose()


def test_readiness_is_503_when_the_database_is_unreachable(database_down: TestClient) -> None:
    assert database_down.get("/api/v1/ready").status_code == 503
    # Liveness must not depend on the database.
    assert database_down.get("/api/v1/health").status_code == 200
