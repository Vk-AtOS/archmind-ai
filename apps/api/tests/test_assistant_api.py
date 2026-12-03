"""Chat API (ARCH-201): scoping, roles, nothing saved by a message, history through revisions, cleanup."""

import uuid
from datetime import timedelta

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import func, select, update

from archmind import cli
from archmind.config import settings
from archmind.db import session_factory, utcnow
from archmind.demo import reset, seed
from archmind.models import AssistantMessage, Brief, DesignOption, UsageEvent
from tests.assistant_helpers import context, living_outside, project, rid
from tests.test_api import add_user, org_admin
from tests.test_demo import PW as DEMO_PW
from tests.test_edits_api import edit
from tests.test_project_data import NAME, _age, count_rows

URL = "/api/v1/options/{}/assistant"


def say(a: TestClient, oid: str, text: str) -> dict[str, object]:
    r = a.post(URL.format(oid) + "/messages", json={"text": text})
    assert r.status_code == 200, r.text
    return r.json()  # type: ignore[no-any-return]


def stored(oid: str | None = None) -> int:
    with session_factory()() as db:
        q = select(func.count()).select_from(AssistantMessage)
        if oid:
            q = q.where(AssistantMessage.option_id == uuid.UUID(oid))
        return db.scalar(q) or 0


def option_count() -> int:
    with session_factory()() as db:
        return db.scalar(select(func.count()).select_from(DesignOption)) or 0


def ext_move_text(oid: str) -> str:
    with context(oid) as ctx:
        return f"extend the {living_outside(ctx)} wall of the living room by 1 mm"


def test_a_message_gets_an_answer_and_saves_no_design(client: TestClient) -> None:
    a, _ = org_admin(client)
    _, oids = project(a)
    st = a.get(URL.format(oids[0])).json()
    assert st["messages"] == [] and st["provider"]["name"] == "mock" and st["can_edit"] is True
    assert st["provider"]["label"] == "Built-in assistant (no AI model)" and st["examples"]
    n = option_count()
    r = say(a, oids[0], ext_move_text(oids[0]))
    prop = r["assistant"]["proposal"]  # type: ignore[index]
    assert prop["ok"] and prop["temperature"]["annual_mean_k"] != 0 and prop["op"]["op"] == "move_wall"
    assert prop["temperature"]["display"] != "0" and r["can_edit"] is True
    assert option_count() == n and stored(oids[0]) == 2  # nothing saved but the conversation
    hist = a.get(URL.format(oids[0])).json()["messages"]
    assert [m["role"] for m in hist] == ["user", "assistant"] and hist[1]["proposal"]["op"] == prop["op"]
    # applying goes through the existing edits route with the proposal's op: one new revision
    ap = edit(a, oids[0], prop["op"])
    assert ap.status_code == 201 and option_count() == n + 1
    with session_factory()() as db:
        row = db.get(DesignOption, uuid.UUID(ap.json()["options"][0]["id"]))
        assert row is not None and row.parent_option_id == uuid.UUID(oids[0]) and row.edit is not None
        assert row.edit["distance_mm"] == 1


@pytest.mark.parametrize("body", [{"text": ""}, {"text": "   "}, {"text": "x" * 1001}, {}, {"text": 5}])
def test_empty_and_long_messages_are_rejected(client: TestClient, body: dict[str, object]) -> None:
    a, _ = org_admin(client)
    _, oids = project(a)
    assert a.post(URL.format(oids[0]) + "/messages", json=body).status_code == 422
    assert stored(oids[0]) == 0
    assert a.post(URL.format(oids[0]) + "/messages", json={"text": "x" * 1000}).status_code == 200


def test_sign_in_and_organisation_scoping(client: TestClient) -> None:
    a, _ = org_admin(client)
    b, _ = org_admin(client)
    _, oids = project(a)
    anon = TestClient(client.app)
    assert anon.get(URL.format(oids[0])).status_code == 401
    assert anon.post(URL.format(oids[0]) + "/messages", json={"text": "help"}).status_code == 401
    assert b.get(URL.format(oids[0])).status_code == 404
    assert b.post(URL.format(oids[0]) + "/messages", json={"text": "help"}).status_code == 404
    assert a.get(URL.format(uuid.uuid4())).status_code == 404
    assert stored(oids[0]) == 0
    say(a, oids[0], "help")
    assert b.get(URL.format(oids[0])).status_code == 404


@pytest.mark.parametrize(
    ("role", "can"),
    [
        ("admin", True),
        ("project_manager", True),
        ("contributor", True),
        ("reviewer", False),
        ("viewer", False),
    ],
)
def test_every_role_can_ask_only_editors_can_apply(client: TestClient, role: str, can: bool) -> None:
    admin, _ = org_admin(client)
    _, oids = project(admin)
    c = admin if role == "admin" else add_user(admin, role)
    assert c.get(URL.format(oids[0])).json()["can_edit"] is can
    r = say(c, oids[0], ext_move_text(oids[0]))
    assert r["can_edit"] is can and r["assistant"]["proposal"]["ok"]  # type: ignore[index]
    op = r["assistant"]["proposal"]["op"]  # type: ignore[index]
    n = option_count()
    got = edit(c, oids[0], op).status_code
    assert got == (201 if can else 403) and option_count() == n + (1 if can else 0)


def test_the_rate_limit_is_per_user(client: TestClient, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(settings, "assistant_messages_per_minute", 2)
    admin, _ = org_admin(client)
    _, oids = project(admin)
    other = add_user(admin, "contributor")
    say(admin, oids[0], "help")
    say(admin, oids[0], "help")
    r = admin.post(URL.format(oids[0]) + "/messages", json={"text": "help"})
    assert r.status_code == 429 and "too fast" in r.json()["detail"]
    say(other, oids[0], "help")  # another user is not affected
    assert stored(oids[0]) == 6


def test_usage_events_are_recorded_with_ids_only(client: TestClient) -> None:
    a, _ = org_admin(client)
    pid, oids = project(a)
    say(a, oids[0], "help")
    with session_factory()() as db:
        ev = list(
            db.scalars(
                select(UsageEvent).where(
                    UsageEvent.kind == "assistant_asked", UsageEvent.project_id == uuid.UUID(pid)
                )
            )
        )
    assert len(ev) == 1 and str(ev[0].project_id) == pid


def test_a_revision_starts_with_its_parents_conversation(client: TestClient) -> None:
    a, _ = org_admin(client)
    _, oids = project(a)
    root = oids[0]
    say(a, root, "help")
    new = edit(
        a, root, {"op": "move_wall", "room_id": rid_of(root, "Kitchen"), "side": "rear", "distance_mm": 3}
    )
    child = new.json()["options"][0]["id"]
    say(a, root, "add a bedroom")  # sent on the parent after the revision exists: not in the revision
    first = a.get(URL.format(child)).json()["messages"]
    assert [m["text"] for m in first if m["role"] == "user"] == ["help"]
    say(a, child, "what changed?")
    grand = edit(
        a, child, {"op": "move_wall", "room_id": rid_of(root, "Kitchen"), "side": "rear", "distance_mm": 4}
    )
    gid = grand.json()["options"][0]["id"]
    users = [m["text"] for m in a.get(URL.format(gid)).json()["messages"] if m["role"] == "user"]
    assert users == ["help", "what changed?"]
    assert [m["text"] for m in a.get(URL.format(root)).json()["messages"] if m["role"] == "user"] == [
        "help",
        "add a bedroom",
    ]
    last = a.get(URL.format(child)).json()["messages"]
    assert "Compared with" in last[-1]["text"] and "option-1" in last[-1]["text"]


def rid_of(oid: str, name: str) -> str:
    with context(oid) as ctx:
        return rid(ctx, name)


def test_deleting_a_project_removes_its_conversations(client: TestClient) -> None:
    a, _ = org_admin(client)
    pid, oids = project(a)
    keep, keep_opts = project(a)
    say(a, oids[0], "help")
    child = edit(
        a,
        oids[0],
        {"op": "move_wall", "room_id": rid_of(oids[0], "Kitchen"), "side": "rear", "distance_mm": 3},
    ).json()["options"][0]["id"]
    say(a, child, "help")
    say(a, keep_opts[0], "help")
    assert stored() >= 6
    before = stored()
    r = a.request("DELETE", f"/api/v1/projects/{pid}", json={"confirm": NAME})
    assert r.status_code == 204
    assert stored(oids[0]) == 0 and stored(child) == 0 and stored() == before - 4
    assert count_rows(pid) == dict.fromkeys(count_rows(pid), 0) and stored(keep_opts[0]) == 2
    audit = [e for e in a.get("/api/v1/audit").json() if e["action"] == "project.delete"]
    assert audit[0]["meta"]["assistant_messages"] == 4


def test_retention_removes_conversations(client: TestClient, monkeypatch: pytest.MonkeyPatch) -> None:
    a, _ = org_admin(client)
    old, old_opts = project(a)
    say(a, old_opts[0], "help")
    _age(old, 400)
    with session_factory()() as db:  # the chat itself is old too
        db.execute(update(AssistantMessage).values(created_at=utcnow() - timedelta(days=400)))
        db.commit()
    monkeypatch.setattr(settings, "retention_days", 365)
    assert cli.retention(delete=True) >= 1
    assert stored(old_opts[0]) == 0 and count_rows(old)["options"] == 0


def test_demo_reset_removes_conversations(client: TestClient) -> None:
    with session_factory()() as db:
        seed(db, DEMO_PW)
        org = reset(db, password=DEMO_PW).org_id
    from archmind.demo import DEMO_USERS

    c = TestClient(client.app)
    assert (
        c.post("/api/v1/auth/login", json={"email": DEMO_USERS["admin"][0], "password": DEMO_PW}).status_code
        == 200
    )
    pr = c.get("/api/v1/projects").json()[0]
    first = c.get(f"/api/v1/projects/{pr['id']}/briefs").json()[0]["options"][0]["id"]
    say(c, first, "help")
    say(c, first, "add a bedroom")
    with session_factory()() as db:
        n = db.scalar(
            select(func.count()).select_from(AssistantMessage).where(AssistantMessage.org_id == org)
        )
        assert n == 4
        reset(db, password=DEMO_PW)
        assert (
            db.scalar(
                select(func.count()).select_from(AssistantMessage).where(AssistantMessage.org_id == org)
            )
            == 0
        )


def test_the_conversation_holds_no_project_name_or_location(client: TestClient) -> None:
    a, _ = org_admin(client)
    _, oids = project(a)
    say(a, oids[0], ext_move_text(oids[0]))
    with session_factory()() as db:
        blob = " ".join(str(m.content) for m in db.scalars(select(AssistantMessage)))
        assert db.scalar(select(func.count()).select_from(Brief)) is not None
    assert NAME not in blob and "Somewhere" not in blob
