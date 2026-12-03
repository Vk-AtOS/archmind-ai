"""Project archive, deletion and retention (ARCH-94)."""

import io
import json
import uuid
import zipfile
from datetime import timedelta

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import func, select, update

from archmind import cli
from archmind.config import settings
from archmind.db import session_factory, utcnow
from archmind.models import (
    ActualCost,
    AuditEvent,
    Brief,
    DesignOption,
    LayoutRating,
    OptionInterior,
    OrgRateTable,
    Project,
)
from tests.test_api import BRIEF, add_user, org_admin

NAME = "Delete Me Villa"
PLACE = "Secret Street 12"


def rich_project(a: TestClient) -> tuple[str, list[str]]:
    """A project with a rating, an actual cost and a saved interior on its options."""
    assert a.put("/api/v1/org/settings", json={"data_use_opt_in": True}).status_code == 200
    pr = a.post("/api/v1/projects", json={"name": NAME, "location": PLACE}).json()
    b = a.post(f"/api/v1/projects/{pr['id']}/briefs", json=BRIEF).json()
    oids = [o["id"] for o in b["options"]]
    rating = dict(usability=4, circulation=4, daylight=4, buildability=4, client_ready=4)
    assert a.put(f"/api/v1/options/{oids[0]}/rating", json=rating).status_code == 200
    cost = {"total": 1000000, "currency": "INR"}
    assert a.post(f"/api/v1/options/{oids[0]}/actual-costs", json=cost).status_code == 201
    interior = a.get(f"/api/v1/options/{oids[0]}/interior").json()
    saved = a.put(
        f"/api/v1/options/{oids[0]}/interior", json={"base_revision": 0, "interior": interior["interior"]}
    )
    assert saved.status_code == 200, saved.text
    return str(pr["id"]), oids


def count_rows(pid: str) -> dict[str, int]:
    with session_factory()() as db:
        briefs = select(Brief.id).where(Brief.project_id == uuid.UUID(pid))
        opts = select(DesignOption.id).where(DesignOption.brief_id.in_(briefs))
        n = lambda m, col=None: db.scalar(  # noqa: E731
            select(func.count()).select_from(m).where(col.in_(opts) if col is not None else True)
        )
        return {
            "project": db.scalar(
                select(func.count()).select_from(Project).where(Project.id == uuid.UUID(pid))
            )
            or 0,
            "briefs": db.scalar(
                select(func.count()).select_from(Brief).where(Brief.project_id == uuid.UUID(pid))
            )
            or 0,
            "options": n(DesignOption, DesignOption.id) or 0,
            "ratings": n(LayoutRating, LayoutRating.option_id) or 0,
            "costs": n(ActualCost, ActualCost.option_id) or 0,
            "interiors": n(OptionInterior, OptionInterior.option_id) or 0,
        }


def test_archive_holds_json_export_and_generated_files(client: TestClient) -> None:
    a, _ = org_admin(client)
    pid, oids = rich_project(a)
    r = a.get(f"/api/v1/projects/{pid}/archive.zip")
    assert r.status_code == 200 and r.headers["content-type"] == "application/zip"
    z = zipfile.ZipFile(io.BytesIO(r.content))
    names = z.namelist()
    manifest = json.loads(z.read("manifest.json"))
    assert {f["path"] for f in manifest["files"]} == set(names) - {"manifest.json"}
    assert z.read("project.json") == a.get(f"/api/v1/projects/{pid}/export.json").content
    assert sum(n.endswith("/model.ifc") for n in names) == 3
    assert sum(n.endswith("/estimate.csv") for n in names) == 3
    assert any(n.endswith("plan-floor-1.svg") for n in names)
    assert z.read(next(n for n in names if n.endswith("model.ifc"))).startswith(b"ISO-10303")
    assert "rate-table.json" not in names  # the built-in sample table is not private
    events = [e for e in a.get("/api/v1/audit").json() if e["action"] == "project.export_archive"]
    assert len(events) == 1 and events[0]["meta"]["format"] == "zip"


def test_private_rate_table_only_in_its_own_organisations_archive(client: TestClient) -> None:
    a, _ = org_admin(client)
    b, _ = org_admin(client)
    sample = a.get("/api/v1/rate-tables/template.csv").text.splitlines()
    csv = "\n".join([sample[0], *[f"{ln}{i + 100}" for i, ln in enumerate(sample[1:])]])
    t = a.post(
        "/api/v1/rate-tables",
        json={
            "name": "Mine",
            "city": "Pune",
            "source": "own quotes",
            "effective_from": "2026-01-01",
            "csv": csv,
        },
    )
    assert t.status_code == 201, t.text
    pa = a.post("/api/v1/projects", json={"name": "A"}).json()["id"]
    assert a.put(f"/api/v1/projects/{pa}/rate-table", json={"rate_table": t.json()["id"]}).status_code == 200
    pb = b.post("/api/v1/projects", json={"name": "B"}).json()["id"]
    assert b.post(f"/api/v1/projects/{pb}/briefs", json=BRIEF).status_code == 201
    za = zipfile.ZipFile(io.BytesIO(a.get(f"/api/v1/projects/{pa}/archive.zip").content))
    table = json.loads(za.read("rate-table.json"))
    assert table["id"] == t.json()["id"] and len(table["rates"]) > 3
    zb = zipfile.ZipFile(io.BytesIO(b.get(f"/api/v1/projects/{pb}/archive.zip").content))
    assert "rate-table.json" not in zb.namelist() and t.json()["id"] not in zb.read("project.json").decode()


def test_archive_and_delete_need_admin_and_hide_other_tenants(client: TestClient) -> None:
    a, _ = org_admin(client)
    b, _ = org_admin(client)
    pm = add_user(a, "project_manager")
    pid, _ = rich_project(a)
    assert pm.get(f"/api/v1/projects/{pid}/archive.zip").status_code == 403
    assert pm.request("DELETE", f"/api/v1/projects/{pid}", json={"confirm": NAME}).status_code == 403
    for r in (
        b.get(f"/api/v1/projects/{pid}/archive.zip"),
        b.request("DELETE", f"/api/v1/projects/{pid}", json={"confirm": NAME}),
    ):  # 404 with the same text as a missing project: nothing about this one is revealed
        assert r.status_code == 404 and r.json() == {"detail": "project not found"}
    missing = b.get(f"/api/v1/projects/{uuid.uuid4()}/archive.zip")
    assert missing.json() == {"detail": "project not found"}
    assert client.get(f"/api/v1/projects/{pid}/archive.zip").status_code == 401
    assert a.get(f"/api/v1/projects/{pid}").status_code == 200  # still there
    assert count_rows(pid)["options"] == 3


def test_delete_needs_the_project_name_and_removes_everything(client: TestClient) -> None:
    a, _ = org_admin(client)
    keep, _ = rich_project(a)
    pid, oids = rich_project(a)
    before = count_rows(pid)
    assert before == {"project": 1, "briefs": 1, "options": 3, "ratings": 1, "costs": 1, "interiors": 1}
    wrong = a.request("DELETE", f"/api/v1/projects/{pid}", json={"confirm": "nope"})
    assert wrong.status_code == 422 and count_rows(pid) == before
    assert a.request("DELETE", f"/api/v1/projects/{pid}", json={}).status_code == 422

    assert a.request("DELETE", f"/api/v1/projects/{pid}", json={"confirm": NAME}).status_code == 204
    assert count_rows(pid) == dict.fromkeys(before, 0)
    assert a.get(f"/api/v1/projects/{pid}").status_code == 404
    assert a.get(f"/api/v1/options/{oids[0]}").status_code == 404
    assert a.request("DELETE", f"/api/v1/projects/{pid}", json={"confirm": NAME}).status_code == 404
    assert count_rows(keep)["options"] == 3  # the other project is untouched
    assert a.get(f"/api/v1/projects/{keep}/export.json").status_code == 200


def test_deletion_audit_event_survives_without_personal_data(client: TestClient) -> None:
    a, _ = org_admin(client)
    me = a.get("/api/v1/me").json()
    pid, _ = rich_project(a)
    assert a.request("DELETE", f"/api/v1/projects/{pid}", json={"confirm": NAME}).status_code == 204
    events = a.get("/api/v1/audit").json()
    (e,) = [x for x in events if x["action"] == "project.delete"]
    assert e["target"] == pid and e["actor_id"] == me["id"]
    assert e["meta"] == {
        "reason": "admin_request",
        "briefs": 1,
        "options": 3,
        "ratings": 1,
        "actual_costs": 1,
        "interiors": 1,
        "files": 0,
        "feedback": 0,
        "usage_events": 2,  # brief_created and options_generated
        "idempotency_keys": 0,
        "assistant_messages": 0,
    }
    assert (
        NAME not in json.dumps(events)
        and PLACE not in json.dumps(events)
        and me["email"] not in json.dumps(events)
    )
    assert any(x["action"] == "project.create" and x["target"] == pid for x in events)  # history stays


def test_org_rate_tables_survive_project_deletion(client: TestClient) -> None:
    a, _ = org_admin(client)
    pid, _ = rich_project(a)
    with session_factory()() as db:
        before = db.scalar(select(func.count()).select_from(OrgRateTable)) or 0
    assert a.request("DELETE", f"/api/v1/projects/{pid}", json={"confirm": NAME}).status_code == 204
    with session_factory()() as db:
        assert db.scalar(select(func.count()).select_from(OrgRateTable)) == before


def _age(pid: str, days: int) -> None:
    """Pretend the project's last activity was `days` ago."""
    old = utcnow() - timedelta(days=days)
    with session_factory()() as db:
        db.execute(update(Project).where(Project.id == uuid.UUID(pid)).values(created_at=old))
        db.execute(update(Brief).where(Brief.project_id == uuid.UUID(pid)).values(created_at=old))
        opts = select(DesignOption.id).where(
            DesignOption.brief_id.in_(select(Brief.id).where(Brief.project_id == uuid.UUID(pid)))
        )
        db.execute(update(LayoutRating).where(LayoutRating.option_id.in_(opts)).values(at=old))
        db.execute(update(ActualCost).where(ActualCost.option_id.in_(opts)).values(at=old))
        db.execute(update(OptionInterior).where(OptionInterior.option_id.in_(opts)).values(updated_at=old))
        db.commit()


def test_retention_is_a_dry_run_unless_delete_is_asked(
    client: TestClient, capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    a, _ = org_admin(client)
    old, _ = rich_project(a)
    recent, _ = rich_project(a)
    _age(old, 400)
    monkeypatch.setattr(settings, "retention_days", 0)
    assert cli.retention() == 0 and "retention is off" in capsys.readouterr().out
    assert count_rows(old)["options"] == 3

    monkeypatch.setattr(settings, "retention_days", 365)
    assert cli.retention() == 1
    out = capsys.readouterr().out
    assert f"would delete project {old}" in out and recent not in out
    assert NAME not in out and PLACE not in out  # ids and counts only
    assert count_rows(old)["options"] == 3  # dry run removed nothing

    assert cli.retention(delete=True) == 1
    assert f"deleted project {old}" in capsys.readouterr().out
    assert count_rows(old) == dict.fromkeys(count_rows(old), 0)
    assert count_rows(recent)["options"] == 3
    with session_factory()() as db:
        e = db.scalar(
            select(AuditEvent).where(AuditEvent.action == "project.delete", AuditEvent.target == old)
        )
        assert e is not None and e.actor_id is None and e.meta["reason"] == "retention"
