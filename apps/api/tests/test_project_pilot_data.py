"""Deleting a project, or running retention, also removes its pilot feedback and usage events (ARCH-94).

Both tables point at projects (and feedback at options) with foreign keys, so deletion used to fail with
ForeignKeyViolation once anyone had opened an option or sent feedback."""

import json
import uuid

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import func, select

from archmind import cli
from archmind.config import settings
from archmind.db import session_factory
from archmind.models import AuditEvent, PilotFeedback, UsageEvent
from tests.test_api import org_admin
from tests.test_project_data import NAME, PLACE, _age, count_rows, rich_project

FEEDBACK = {"would_use": "yes", "estimate_close": "no", "area": "estimate", "comment": "private remark"}


def add_pilot_data(a: TestClient, pid: str, oids: list[str]) -> None:
    """Feedback about the project and about an option, plus a client-side event; opening an option and
    creating the brief already recorded server-side events."""
    assert a.get(f"/api/v1/options/{oids[0]}").status_code == 200  # option_opened
    body = {**FEEDBACK, "project_id": pid}
    assert a.post("/api/v1/pilot/feedback", json=body).status_code == 201
    assert a.post("/api/v1/pilot/feedback", json={**body, "option_id": oids[1]}).status_code == 201
    assert (
        a.post("/api/v1/pilot/events", json={"option_id": oids[0], "kind": "report_exported"}).status_code
        == 204
    )


def pilot_rows(pid: str) -> tuple[int, int]:
    with session_factory()() as db:
        n = lambda m: db.scalar(select(func.count()).select_from(m).where(m.project_id == uuid.UUID(pid)))  # noqa: E731
        return n(PilotFeedback) or 0, n(UsageEvent) or 0


def org_pilot_rows(email_org: TestClient) -> tuple[int, int]:
    org_id = email_org.get("/api/v1/me").json()["org_id"]
    with session_factory()() as db:
        n = lambda m: db.scalar(select(func.count()).select_from(m).where(m.org_id == uuid.UUID(org_id)))  # noqa: E731
        return n(PilotFeedback) or 0, n(UsageEvent) or 0


def test_delete_removes_feedback_and_usage_events_of_that_project_only(client: TestClient) -> None:
    a, _ = org_admin(client)
    other_org, _ = org_admin(client)
    keep, keep_oids = rich_project(a)
    pid, oids = rich_project(a)
    add_pilot_data(a, keep, keep_oids)
    add_pilot_data(a, pid, oids)
    foreign, foreign_oids = rich_project(other_org)
    add_pilot_data(other_org, foreign, foreign_oids)
    before_keep, before_foreign = pilot_rows(keep), pilot_rows(foreign)
    assert pilot_rows(pid) == (2, 4) and before_keep == (2, 4)  # brief_created, options_generated, 2 more

    r = a.request("DELETE", f"/api/v1/projects/{pid}", json={"confirm": NAME})
    assert r.status_code == 204, r.text  # used to be 500: ForeignKeyViolation usage_events_project_id_fkey
    assert pilot_rows(pid) == (0, 0) and count_rows(pid)["project"] == 0
    assert pilot_rows(keep) == before_keep and pilot_rows(foreign) == before_foreign
    assert org_pilot_rows(other_org) == before_foreign


def test_deletion_audit_counts_feedback_and_events_without_personal_data(client: TestClient) -> None:
    a, _ = org_admin(client)
    me = a.get("/api/v1/me").json()
    pid, oids = rich_project(a)
    add_pilot_data(a, pid, oids)
    assert a.request("DELETE", f"/api/v1/projects/{pid}", json={"confirm": NAME}).status_code == 204
    events = a.get("/api/v1/audit").json()
    (e,) = [x for x in events if x["action"] == "project.delete"]
    assert e["meta"]["feedback"] == 2 and e["meta"]["usage_events"] == 4
    text = json.dumps(events)
    assert NAME not in text and PLACE not in text and FEEDBACK["comment"] not in text
    assert me["email"] not in text


def test_retention_delete_removes_feedback_and_usage_events(
    client: TestClient, capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    a, _ = org_admin(client)
    old, old_oids = rich_project(a)
    recent, recent_oids = rich_project(a)
    add_pilot_data(a, old, old_oids)
    add_pilot_data(a, recent, recent_oids)
    _age(old, 400)
    monkeypatch.setattr(settings, "retention_days", 365)

    assert cli.retention() == 1  # dry run lists the counts and removes nothing
    out = capsys.readouterr().out
    assert "'feedback': 2" in out and "'usage_events': 4" in out and pilot_rows(old) == (2, 4)

    assert cli.retention(delete=True) == 1  # used to fail with ForeignKeyViolation
    assert f"deleted project {old}" in capsys.readouterr().out
    assert pilot_rows(old) == (0, 0) and count_rows(old)["project"] == 0
    assert pilot_rows(recent) == (2, 4) and count_rows(recent)["project"] == 1
    with session_factory()() as db:
        e = db.scalar(
            select(AuditEvent).where(AuditEvent.action == "project.delete", AuditEvent.target == old)
        )
        assert e is not None and e.meta["feedback"] == 2 and e.meta["usage_events"] == 4
