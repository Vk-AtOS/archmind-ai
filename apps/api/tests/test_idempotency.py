import uuid

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError

from archmind import obs
from archmind.db import session_factory
from archmind.models import Brief, IdempotencyKey, Project
from archmind.retry import RetryableError, RetryPolicy, run_with_retry
from tests.test_api import BRIEF, org_admin

H = "Idempotency-Key"


def count(model: type, **where: object) -> int:
    with session_factory()() as db:
        q = select(func.count()).select_from(model)
        for k, v in where.items():
            q = q.where(getattr(model, k) == v)
        return db.scalar(q) or 0


def test_same_key_same_project_returns_first_result(client: TestClient) -> None:
    a, _ = org_admin(client)
    k = {H: "create-" + uuid.uuid4().hex}
    r1 = a.post("/api/v1/projects", json={"name": "House"}, headers=k)
    r2 = a.post("/api/v1/projects", json={"name": "House"}, headers=k)
    assert r1.status_code == 201 and r2.status_code == 201
    assert r2.json() == r1.json() and r2.headers["idempotent-replayed"] == "true"
    assert "idempotent-replayed" not in r1.headers
    assert len(a.get("/api/v1/projects").json()) == 1


def test_same_key_different_request_is_rejected(client: TestClient) -> None:
    a, _ = org_admin(client)
    k = {H: "k-" + uuid.uuid4().hex}
    assert a.post("/api/v1/projects", json={"name": "One"}, headers=k).status_code == 201
    r = a.post("/api/v1/projects", json={"name": "Two"}, headers=k)
    assert r.status_code == 422 and "different request" in r.json()["detail"]
    assert len(a.get("/api/v1/projects").json()) == 1


def test_brief_replay_does_not_generate_a_second_brief(client: TestClient) -> None:
    a, _ = org_admin(client)
    pid = a.post("/api/v1/projects", json={"name": "P"}).json()["id"]
    k = {H: "brief-" + uuid.uuid4().hex}
    r1 = a.post(f"/api/v1/projects/{pid}/briefs", json=BRIEF, headers=k)
    r2 = a.post(f"/api/v1/projects/{pid}/briefs", json=BRIEF, headers=k)
    assert r1.status_code == 201 and r2.json() == r1.json()
    assert count(Brief, project_id=uuid.UUID(pid)) == 1
    changed = {**BRIEF, "floors": 1}
    assert a.post(f"/api/v1/projects/{pid}/briefs", json=changed, headers=k).status_code == 422
    assert count(Brief, project_id=uuid.UUID(pid)) == 1
    # without a key the write is not deduplicated
    a.post(f"/api/v1/projects/{pid}/briefs", json=BRIEF)
    assert count(Brief, project_id=uuid.UUID(pid)) == 2


def test_same_key_is_reused_for_another_project_is_rejected(client: TestClient) -> None:
    a, _ = org_admin(client)
    p1 = a.post("/api/v1/projects", json={"name": "A"}).json()["id"]
    p2 = a.post("/api/v1/projects", json={"name": "B"}).json()["id"]
    k = {H: "shared-" + uuid.uuid4().hex}
    assert a.post(f"/api/v1/projects/{p1}/briefs", json=BRIEF, headers=k).status_code == 201
    assert a.post(f"/api/v1/projects/{p2}/briefs", json=BRIEF, headers=k).status_code == 422


def test_keys_are_scoped_per_organisation(client: TestClient) -> None:
    a, _ = org_admin(client)
    b, _ = org_admin(client)
    k = {H: "same-key-" + uuid.uuid4().hex}
    ra = a.post("/api/v1/projects", json={"name": "X"}, headers=k)
    rb = b.post("/api/v1/projects", json={"name": "Y"}, headers=k)
    assert ra.status_code == rb.status_code == 201
    assert "idempotent-replayed" not in rb.headers and rb.json()["name"] == "Y"
    assert count(Project, name="Y") == 1


def test_failed_request_does_not_consume_the_key(client: TestClient) -> None:
    a, _ = org_admin(client)
    pid = a.post("/api/v1/projects", json={"name": "P"}).json()["id"]
    k = {H: "retry-" + uuid.uuid4().hex}
    assert a.post(f"/api/v1/projects/{pid}/briefs", json={"floors": 99}, headers=k).status_code == 422
    assert a.post(f"/api/v1/projects/{pid}/briefs", json=BRIEF, headers=k).status_code == 201


def test_bad_key_is_rejected(client: TestClient) -> None:
    a, _ = org_admin(client)
    assert a.post("/api/v1/projects", json={"name": "P"}, headers={H: "has space"}).status_code == 422
    assert a.post("/api/v1/projects", json={"name": "P"}, headers={H: "x" * 201}).status_code == 422


def test_keys_are_not_in_the_audit_trail_and_the_table_enforces_uniqueness(client: TestClient) -> None:
    a, _ = org_admin(client)
    k = "audit-" + uuid.uuid4().hex
    pid = a.post("/api/v1/projects", json={"name": "P"}, headers={H: k}).json()["id"]
    a.post("/api/v1/projects", json={"name": "P"}, headers={H: k})  # replay
    events = a.get("/api/v1/audit").json()
    assert not [e for e in events if "idempotency" in e["action"] or e["target"] == k]
    assert [e["action"] for e in events].count("project.create") == 1  # the replay audited nothing
    with session_factory()() as db:
        row = db.scalar(select(IdempotencyKey).where(IdempotencyKey.key == k))
        assert row is not None and row.status_code == 201 and row.response["id"] == pid
        db.add(
            IdempotencyKey(org_id=row.org_id, key=k, request_fingerprint="x", response={}, status_code=201)
        )
        with pytest.raises(IntegrityError):
            db.commit()


# --- retry -----------------------------------------------------------------------------------------


def test_retry_succeeds_after_transient_failures_with_backoff() -> None:
    obs.metrics.reset()
    waits: list[float] = []
    results: list[int] = []

    def attempt(n: int) -> str:
        if n < 3:
            raise RetryableError("upstream busy")
        results.append(n)
        return "done"

    assert run_with_retry("t", attempt, RetryPolicy(max_attempts=4, base_delay=1), waits.append) == "done"
    assert waits == [1.0, 2.0] and results == [3]  # exactly one result, from the third try
    assert obs.metrics.jobs == {"started": 1, "retrying": 2, "succeeded": 1}


def test_retry_is_bounded_and_reraises() -> None:
    obs.metrics.reset()
    calls: list[int] = []

    def attempt(n: int) -> None:
        calls.append(n)
        raise RetryableError("still busy")

    with pytest.raises(RetryableError):
        run_with_retry("t", attempt, RetryPolicy(max_attempts=3), lambda s: None)
    assert calls == [1, 2, 3] and obs.metrics.jobs["failed"] == 1


def test_non_retryable_error_is_not_retried() -> None:
    calls: list[int] = []

    def attempt(n: int) -> None:
        calls.append(n)
        raise ValueError("bad input")

    with pytest.raises(ValueError):
        run_with_retry("t", attempt, sleep=lambda s: pytest.fail("must not wait"))
    assert calls == [1]


def test_backoff_is_capped() -> None:
    p = RetryPolicy(base_delay=1, factor=10, max_delay=5)
    assert [p.delay(i) for i in (1, 2, 3)] == [1, 5, 5]


def test_retried_write_leaves_no_duplicate_when_attempt_rolls_back(client: TestClient) -> None:
    """An attempt that fails after writing must roll back, so the retry's write is the only one."""
    a, _ = org_admin(client)
    pid = uuid.UUID(a.post("/api/v1/projects", json={"name": "Retry"}).json()["id"])
    with session_factory()() as db:
        project = db.get(Project, pid)
        assert project is not None
        org_id, user_id = project.org_id, project.created_by

    def attempt(n: int) -> int:
        with session_factory()() as db:  # one transaction per attempt
            db.add(Project(org_id=org_id, name="retried-write", created_by=user_id))
            db.flush()
            if n == 1:
                raise RetryableError("lost connection after the write")  # session closes: rolled back
            db.commit()
            return n

    assert run_with_retry("write", attempt, RetryPolicy(base_delay=0), lambda s: None) == 2
    assert count(Project, name="retried-write") == 1
