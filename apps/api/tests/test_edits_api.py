"""Edit engine API (ARCH-200): revisions, scoping, roles, idempotency, deletion, retention, demo reset."""

import json
import uuid

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import func, select, update

from archmind import cli
from archmind.config import settings
from archmind.db import session_factory
from archmind.demo import reset, seed
from archmind.models import AuditEvent, Brief, DesignOption, UsageEvent
from tests.test_api import BRIEF, add_user, org_admin
from tests.test_demo import PW as DEMO_PW
from tests.test_project_data import NAME, _age, count_rows

MOVE = {"op": "move_wall", "room_id": "F0-Living", "side": "front", "distance_mm": 1}
H = "Idempotency-Key"


def project_with_options(a: TestClient) -> tuple[str, list[str]]:
    pr = a.post("/api/v1/projects", json={"name": NAME, "location": "Somewhere"}).json()
    b = a.post(f"/api/v1/projects/{pr['id']}/briefs", json=BRIEF).json()
    return pr["id"], [o["id"] for o in b["options"]]


def edit(a: TestClient, oid: str, op: dict[str, object] | None = None, **kw: object):
    return a.post(f"/api/v1/options/{oid}/edits", json=op or MOVE, **kw)  # type: ignore[arg-type]


def option_row(oid: str) -> DesignOption:
    with session_factory()() as db:
        o = db.get(DesignOption, uuid.UUID(oid))
        assert o is not None
        db.expunge(o)
        return o


def test_apply_makes_a_child_and_leaves_the_parent_byte_for_byte(client: TestClient) -> None:
    a, _ = org_admin(client)
    _, oids = project_with_options(a)
    before_row = json.dumps(option_row(oids[0]).layout, sort_keys=True)
    before_api = a.get(f"/api/v1/options/{oids[0]}").text
    r = edit(a, oids[0])
    assert r.status_code == 201, r.text
    body = r.json()
    (new,) = body["options"]
    assert body["kind"] == "revision" and new["parent_option_id"] == oids[0] and new["label"].endswith(" r2")
    assert json.dumps(option_row(oids[0]).layout, sort_keys=True) == before_row
    assert a.get(f"/api/v1/options/{oids[0]}").text == before_api
    child = option_row(new["id"])
    assert (
        child.parent_option_id == uuid.UUID(oids[0])
        and child.edit == {**MOVE, "floor": None}
        and child.created_by is not None
    )
    assert child.brief_id == option_row(oids[0]).brief_id


def test_one_millimetre_survives_save_and_reload_exactly(client: TestClient) -> None:
    a, _ = org_admin(client)
    _, oids = project_with_options(a)
    old = a.get(f"/api/v1/options/{oids[0]}").json()["layout"]
    new_id = edit(a, oids[0]).json()["options"][0]["id"]
    for source in (option_row(new_id).layout, a.get(f"/api/v1/options/{new_id}").json()["layout"]):
        living_old = next(r for f in old["floors"] for r in f["rooms"] if r["id"] == "F0-Living")["rect"]
        living_new = next(r for f in source["floors"] for r in f["rooms"] if r["id"] == "F0-Living")["rect"]
        assert living_new["y"] == round(living_old["y"] - 0.001, 4)  # stored value, not just close
        assert living_new["d"] == round(living_old["d"] + 0.001, 4)
    again = edit(a, new_id, {**MOVE, "distance_mm": 0.1}).json()["options"][0]["id"]
    rect = next(r for r in option_row(again).layout["floors"][0]["rooms"] if r["id"] == "F0-Living")["rect"]
    assert rect["y"] == round(living_old["y"] - 0.0011, 4)


def test_a_revision_is_an_ordinary_option_everywhere(client: TestClient) -> None:
    a, _ = org_admin(client)
    _, oids = project_with_options(a)
    new_id = edit(a, oids[0], {**MOVE, "distance_mm": 150}).json()["options"][0]["id"]
    d = a.get(f"/api/v1/options/{new_id}")
    assert d.status_code == 200
    body = d.json()
    assert body["checks"] and body["estimate"]["total"] > 0 and body["quantities"]["lines"] and body["walls"]
    for level in (0, 1):
        r = a.get(f"/api/v1/options/{new_id}/plans/{level}.svg")
        assert r.status_code == 200 and r.text.startswith("<svg")
    assert a.get(f"/api/v1/options/{new_id}/plans/0.svg?units=mm").status_code == 200
    ifc = a.get(f"/api/v1/options/{new_id}/model.ifc")
    assert ifc.status_code == 200 and b"ISO-10303-21" in ifc.content
    assert a.get(f"/api/v1/options/{new_id}/interior").status_code == 200  # auto-furnished, nothing saved
    assert a.get(f"/api/v1/options/{new_id}/interior").json()["saved"] is False
    rate = dict(usability=4, circulation=4, daylight=4, buildability=4, client_ready=4)
    assert a.put(f"/api/v1/options/{new_id}/rating", json=rate).status_code == 200
    assert (
        a.post(f"/api/v1/options/{new_id}/exports", json={"format": "csv", "sha256": "a" * 64}).status_code
        == 204
    )
    briefs = a.get(f"/api/v1/projects/{body['project_id']}/briefs").json()
    assert len(briefs) == 1 and len(briefs[0]["options"]) == 4  # the revision is listed with its brief


def test_preview_saves_nothing_and_reports_the_difference(client: TestClient) -> None:
    a, _ = org_admin(client)
    pid, oids = project_with_options(a)
    r = a.post(f"/api/v1/options/{oids[0]}/edits/preview", json={**MOVE, "distance_mm": -300})
    assert r.status_code == 200, r.text
    pv = r.json()
    assert pv["kind"] == "revision" and pv["diff"]["rooms"] and pv["notes"]
    assert set(pv["diff"]["checks"]) >= {"newly_failing", "newly_resolved", "unchanged_count"}
    assert pv["diff"]["estimate"]["currency"] == "INR" and "total_delta" in pv["diff"]["estimate"]
    briefs = a.get(f"/api/v1/projects/{pid}/briefs").json()
    assert len(briefs[0]["options"]) == 3  # nothing saved


def test_refusal_is_422_with_a_code_and_message(client: TestClient) -> None:
    a, _ = org_admin(client)
    _, oids = project_with_options(a)
    for path in ("edits/preview", "edits"):
        r = a.post(f"/api/v1/options/{oids[0]}/{path}", json={**MOVE, "distance_mm": 90_000})
        assert r.status_code == 422
        assert r.json()["detail"]["code"] == "bad_distance" and "mm" in r.json()["detail"]["message"]
    r = a.post(f"/api/v1/options/{oids[0]}/edits", json={**MOVE, "room_id": "F9-Nope"})
    assert r.json()["detail"]["code"] == "unknown_room"
    assert a.post(f"/api/v1/options/{oids[0]}/edits", json={"op": "explode"}).status_code == 422
    assert a.get(f"/api/v1/options/{oids[0]}/revisions").json()["children"] == []  # nothing was saved


def test_revision_chain_and_children(client: TestClient) -> None:
    a, _ = org_admin(client)
    _, oids = project_with_options(a)
    r2 = edit(a, oids[0]).json()["options"][0]["id"]
    r3 = edit(a, r2, {**MOVE, "distance_mm": 2}).json()["options"][0]["id"]
    other = edit(a, r2, {**MOVE, "distance_mm": 3}).json()["options"][0]["id"]
    rv = a.get(f"/api/v1/options/{r3}/revisions").json()
    assert [x["revision"] for x in rv["chain"]] == [1, 2, 3]
    assert [x["id"] for x in rv["chain"]] == [oids[0], r2, r3] and rv["option"]["id"] == r3
    assert rv["chain"][0]["root_label"] == rv["option"]["root_label"] and rv["children"] == []
    mid = a.get(f"/api/v1/options/{r2}/revisions").json()
    assert sorted(c["id"] for c in mid["children"]) == sorted([r3, other])
    assert all(c["revision"] == 3 and c["edit"]["op"] == "move_wall" for c in mid["children"])
    root = a.get(f"/api/v1/options/{oids[0]}/revisions").json()
    assert root["option"]["revision"] == 1 and root["option"]["edit"] is None and len(root["children"]) == 1


def test_compare_two_options_of_one_project(client: TestClient) -> None:
    a, _ = org_admin(client)
    _, oids = project_with_options(a)
    r = a.get(f"/api/v1/options/{oids[0]}/compare/{oids[1]}")
    assert r.status_code == 200 and r.json()["estimate"]["total_after"] > 0
    child = edit(a, oids[0], {**MOVE, "distance_mm": 200}).json()["options"][0]["id"]
    d = a.get(f"/api/v1/options/{oids[0]}/compare/{child}").json()
    pv = a.post(f"/api/v1/options/{oids[0]}/edits/preview", json={**MOVE, "distance_mm": 200}).json()["diff"]
    assert (
        d["estimate"]["total_delta"] == pv["estimate"]["total_delta"]
    )  # the saved revision equals its preview
    assert d["rooms"] == pv["rooms"]
    _, other_oids = project_with_options(a)
    assert (
        a.get(f"/api/v1/options/{oids[0]}/compare/{other_oids[0]}").json()["detail"]["code"]
        == "different_projects"
    )


def test_other_organisations_get_404_everywhere(client: TestClient) -> None:
    a, _ = org_admin(client)
    b, _ = org_admin(client)
    _, oids = project_with_options(a)
    _, theirs = project_with_options(b)
    assert b.post(f"/api/v1/options/{oids[0]}/edits/preview", json=MOVE).status_code == 404
    assert edit(b, oids[0]).status_code == 404
    assert b.get(f"/api/v1/options/{oids[0]}/revisions").status_code == 404
    assert b.get(f"/api/v1/options/{theirs[0]}/compare/{oids[0]}").status_code == 404
    assert b.get(f"/api/v1/options/{oids[0]}/compare/{theirs[0]}").status_code == 404
    mine = edit(a, oids[0]).json()["options"][0]["id"]
    assert b.get(f"/api/v1/options/{mine}/revisions").status_code == 404


@pytest.mark.parametrize(
    ("role", "allowed"),
    [
        ("admin", True),
        ("project_manager", True),
        ("contributor", True),
        ("reviewer", False),
        ("viewer", False),
    ],
)
def test_roles_that_may_create_briefs_may_edit(client: TestClient, role: str, allowed: bool) -> None:
    admin, _ = org_admin(client)
    _, oids = project_with_options(admin)
    c = admin if role == "admin" else add_user(admin, role)
    want = (200, 201) if allowed else (403, 403)
    assert c.post(f"/api/v1/options/{oids[0]}/edits/preview", json=MOVE).status_code == want[0]
    assert edit(c, oids[0]).status_code == want[1]
    assert c.get(f"/api/v1/options/{oids[0]}/revisions").status_code == 200  # reading is open to every role
    assert c.get(f"/api/v1/options/{oids[0]}/compare/{oids[1]}").status_code == 200


def test_idempotency_key_replays_and_a_refusal_keeps_the_key(client: TestClient) -> None:
    a, _ = org_admin(client)
    _, oids = project_with_options(a)
    k = {H: "edit-" + uuid.uuid4().hex}
    first = edit(a, oids[0], headers=k)
    again = edit(a, oids[0], headers=k)
    assert first.status_code == again.status_code == 201
    assert again.headers["idempotent-replayed"] == "true" and again.json() == first.json()
    assert len(a.get(f"/api/v1/options/{oids[0]}/revisions").json()["children"]) == 1
    assert (
        edit(a, oids[0], {**MOVE, "distance_mm": 5}, headers=k).status_code == 422
    )  # same key, other request
    k2 = {H: "edit-" + uuid.uuid4().hex}
    assert edit(a, oids[0], {**MOVE, "distance_mm": 90_000}, headers=k2).status_code == 422
    assert edit(a, oids[0], {**MOVE, "distance_mm": 7}, headers=k2).status_code == 201  # key not used up
    assert edit(a, oids[0], {**MOVE, "distance_mm": 90_000}, headers=k2).status_code == 422  # now it is


def test_audit_and_usage_events(client: TestClient) -> None:
    a, _ = org_admin(client)
    pid, oids = project_with_options(a)
    new = edit(a, oids[0]).json()["options"][0]["id"]
    with session_factory()() as db:
        ev = db.scalars(select(AuditEvent).where(AuditEvent.action == "option.edit")).all()
        mine = [e for e in ev if e.target == new]
        assert len(mine) == 1 and mine[0].meta == {"op": "move_wall", "parent": oids[0]}
        kinds = [
            u.kind for u in db.scalars(select(UsageEvent).where(UsageEvent.project_id == uuid.UUID(pid)))
        ]
        assert kinds.count("option_edited") == 1


def test_change_brief_makes_a_new_brief_and_new_options(client: TestClient) -> None:
    a, _ = org_admin(client)
    pid, oids = project_with_options(a)
    op = {"op": "change_brief", "bedrooms": 2, "dining": False}
    pv = a.post(f"/api/v1/options/{oids[0]}/edits/preview", json=op)
    assert pv.status_code == 200 and pv.json()["kind"] == "regeneration" and pv.json()["alternatives"]
    r = edit(a, oids[0], op)
    assert r.status_code == 201, r.text
    body = r.json()
    assert body["kind"] == "regeneration" and len(body["options"]) == 3 and body["brief_id"]
    briefs = a.get(f"/api/v1/projects/{pid}/briefs").json()
    assert len(briefs) == 2
    newest = briefs[0]
    assert newest["id"] == body["brief_id"] and not any(
        r["type"] == "dining" for r in newest["data"]["rooms"]
    )
    assert sum(r["count"] for r in newest["data"]["rooms"] if r["type"] == "bedroom") == 2
    assert any(r["type"] == "dining" for r in briefs[1]["data"]["rooms"])  # the old brief is untouched
    assert {o["id"] for o in briefs[1]["options"]} == set(oids)
    edit_saved = option_row(body["options"][0]["id"]).edit
    assert edit_saved is not None and edit_saved["bedrooms"] == 2 and edit_saved["dining"] is False


def test_deleting_a_project_removes_a_revision_chain(client: TestClient) -> None:
    a, _ = org_admin(client)
    pid, oids = project_with_options(a)
    r2 = edit(a, oids[0]).json()["options"][0]["id"]
    edit(a, r2, {**MOVE, "distance_mm": 2})
    edit(a, oids[0], {**MOVE, "distance_mm": 3})
    assert count_rows(pid)["options"] == 6
    assert a.request("DELETE", f"/api/v1/projects/{pid}", json={"confirm": NAME}).status_code == 204
    assert count_rows(pid) == dict.fromkeys(count_rows(pid), 0)


def test_retention_deletes_chains_and_counts_an_edit_as_activity(
    client: TestClient, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    a, _ = org_admin(client)
    old, old_opts = project_with_options(a)
    edited, edited_opts = project_with_options(a)
    edit(a, old_opts[0])
    edit(a, edit(a, old_opts[1]).json()["options"][0]["id"], {**MOVE, "distance_mm": 2})
    _age(old, 400)
    _age(edited, 400)
    with (
        session_factory()() as db
    ):  # the old project's revisions are old too; the other project is edited now
        ids = select(DesignOption.id).where(
            DesignOption.brief_id.in_(select(Brief.id).where(Brief.project_id == uuid.UUID(old)))
        )
        db.execute(
            update(DesignOption)
            .where(DesignOption.id.in_(ids))
            .values(created_at=func.now() - func.make_interval(0, 0, 0, 400))
        )
        db.commit()
    edit(a, edited_opts[0])  # an edit is activity: this project is not due
    monkeypatch.setattr(settings, "retention_days", 365)
    assert cli.retention(delete=True) == 1
    assert count_rows(old) == dict.fromkeys(count_rows(old), 0)
    assert count_rows(edited)["options"] == 4


def test_demo_reset_removes_revision_chains(client: TestClient) -> None:
    with session_factory()() as db:
        seed(db, DEMO_PW)
        org = reset(db, password=DEMO_PW).org_id
    from archmind.demo import DEMO_USERS

    email = DEMO_USERS["admin"][0]
    c = TestClient(client.app)
    assert c.post("/api/v1/auth/login", json={"email": email, "password": DEMO_PW}).status_code == 200
    pr = c.get("/api/v1/projects").json()[0]
    first = c.get(f"/api/v1/projects/{pr['id']}/briefs").json()[0]["options"][0]["id"]
    r2 = edit(c, first, {**MOVE, "distance_mm": 5}).json()["options"][0]["id"]
    edit(c, r2, {**MOVE, "distance_mm": 6})
    with session_factory()() as db:
        n = db.scalar(select(func.count()).select_from(DesignOption).where(DesignOption.org_id == org))
        reset(db, password=DEMO_PW)
        assert (
            db.scalar(select(func.count()).select_from(DesignOption).where(DesignOption.org_id == org)) == 9
        )
        assert n == 11
