"""Audit events for exports and report downloads (ARCH-90)."""

import hashlib
from typing import Any

from fastapi.testclient import TestClient

from tests.test_api import BRIEF, add_user, org_admin


def setup(a: TestClient) -> tuple[str, str]:
    pr = a.post("/api/v1/projects", json={"name": "Audit me"}).json()
    opt = a.post(f"/api/v1/projects/{pr['id']}/briefs", json=BRIEF).json()["options"][0]
    return str(pr["id"]), str(opt["id"])


def events(a: TestClient, action: str) -> list[dict[str, Any]]:
    return [e for e in a.get("/api/v1/audit").json() if e["action"] == action]


def test_every_download_writes_an_event_with_hash_and_no_content(client: TestClient) -> None:
    a, _ = org_admin(client)
    me = a.get("/api/v1/me").json()
    pid, oid = setup(a)
    ifc = a.get(f"/api/v1/options/{oid}/model.ifc").content
    js = a.get(f"/api/v1/projects/{pid}/export.json").content
    svg = a.get(f"/api/v1/options/{oid}/plans/0.svg?download=true")
    assert "attachment" in svg.headers["content-disposition"]
    for action, target, fmt, body in [
        ("option.export_ifc", oid, "ifc", ifc),
        ("project.export_json", pid, "json", js),
        ("option.export_plan_svg", oid, "svg", svg.content),
    ]:
        (e,) = events(a, action)
        assert e["target"] == target and e["actor_id"] == me["id"] and e["at"]
        assert e["meta"] == {
            "project_id": pid,
            "format": fmt,
            "sha256": hashlib.sha256(body).hexdigest(),
            "bytes": len(body),
        }
        assert "ISO-10303" not in str(e) and "archmind-project" not in str(e)  # hash only, not content


def test_viewing_a_plan_is_not_an_export(client: TestClient) -> None:
    a, _ = org_admin(client)
    _, oid = setup(a)
    assert a.get(f"/api/v1/options/{oid}/plans/0.svg").status_code == 200
    assert events(a, "option.export_plan_svg") == []


def test_browser_built_csv_and_report_are_recorded(client: TestClient) -> None:
    a, _ = org_admin(client)
    pid, oid = setup(a)
    digest = hashlib.sha256(b"x").hexdigest()
    for fmt in ("csv", "report"):
        r = a.post(f"/api/v1/options/{oid}/exports", json={"format": fmt, "sha256": digest})
        assert r.status_code == 204
        (e,) = events(a, f"option.export_{fmt}")
        assert e["meta"] == {"project_id": pid, "format": fmt, "sha256": digest}
    bad = a.post(f"/api/v1/options/{oid}/exports", json={"format": "csv", "sha256": "nothex"})
    assert bad.status_code == 422
    assert (
        a.post(f"/api/v1/options/{oid}/exports", json={"format": "pdf", "sha256": digest}).status_code == 422
    )


def test_viewer_downloads_are_audited_under_the_viewer(client: TestClient) -> None:
    a, _ = org_admin(client)
    v = add_user(a, "viewer")
    pid, _ = setup(a)
    assert v.get(f"/api/v1/projects/{pid}/export.json").status_code == 200
    (e,) = events(a, "project.export_json")
    assert e["actor_id"] == v.get("/api/v1/me").json()["id"]


def test_other_tenant_cannot_record_or_trigger_exports(client: TestClient) -> None:
    a, _ = org_admin(client)
    b, _ = org_admin(client)
    _, oid = setup(a)
    digest = hashlib.sha256(b"x").hexdigest()
    r = b.post(f"/api/v1/options/{oid}/exports", json={"format": "csv", "sha256": digest})
    assert r.status_code == 404 and r.json() == {"detail": "option not found"}
    assert b.get(f"/api/v1/options/{oid}/plans/0.svg?download=true").status_code == 404
    assert events(a, "option.export_csv") == [] and events(b, "option.export_csv") == []
