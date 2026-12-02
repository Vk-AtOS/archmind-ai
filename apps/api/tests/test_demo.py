"""ARCH-105 / ARCH-107: demo seed and reset. Needs the Postgres from conftest."""

import os
import uuid
from collections.abc import Iterator

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from archmind.cli import create_admin
from archmind.db import session_factory
from archmind.demo import (
    DEMO_ORG_NAME,
    DEMO_USERS,
    SAMPLES,
    DemoError,
    brief_for,
    find_demo_org,
    reset,
    resolve_password,
    seed,
)
from archmind.design.checks import run_checks
from archmind.design.layout import generate
from archmind.design.rules import load_pack
from archmind.models import (
    Brief,
    DesignOption,
    IdempotencyKey,
    Membership,
    Organization,
    PilotFeedback,
    Project,
    UsageEvent,
    User,
)

PW = "demo-test-password-1"


@pytest.fixture()
def db(database: None) -> Iterator[Session]:
    with session_factory()() as s:
        yield s


@pytest.fixture()
def demo_org(db: Session) -> uuid.UUID:
    """The demo organisation in its seeded state, with a known password for every demo user."""
    seed(db, PW)
    return reset(db, password=PW).org_id


def snapshot(db: Session, org_id: uuid.UUID) -> dict[str, object]:
    q = lambda m: db.scalar(select(func.count()).select_from(m).where(m.org_id == org_id))  # noqa: E731
    return {
        "projects": sorted(p.name for p in db.scalars(select(Project).where(Project.org_id == org_id))),
        "briefs": q(Brief),
        "options": q(DesignOption),
        "feedback": q(PilotFeedback),
        "usage_events": q(UsageEvent),
        "idempotency_keys": q(IdempotencyKey),
        "members": sorted(
            (m.role, m.user_id.hex) for m in db.scalars(select(Membership).where(Membership.org_id == org_id))
        ),
    }


def foreign_org(db: Session) -> uuid.UUID:
    email = f"other-{uuid.uuid4().hex[:8]}@example.com"
    os.environ["ARCHMIND_ADMIN_PASSWORD"] = PW
    create_admin("Not a demo " + email, email, "Other Admin")
    org = db.scalar(select(Organization).where(Organization.name == "Not a demo " + email))
    assert org is not None
    return org.id


def test_seed_creates_org_users_projects_and_options(db: Session, demo_org: uuid.UUID) -> None:
    org = find_demo_org(db)
    assert org is not None and org.id == demo_org and org.name == DEMO_ORG_NAME
    roles = {m.role for m in db.scalars(select(Membership).where(Membership.org_id == demo_org))}
    assert roles == {"admin", "project_manager", "reviewer", "contributor", "viewer"}
    assert all(e.endswith("@example.com") and not e.endswith(".local") for e, _ in DEMO_USERS.values())
    projects = list(db.scalars(select(Project).where(Project.org_id == demo_org)))
    assert len(projects) == len(SAMPLES) == 3
    assert {
        (b.data["plot_width_m"], b.data["plot_depth_m"])
        for b in db.scalars(select(Brief))
        if b.org_id == demo_org
    } == {(9.144, 12.192), (9.144, 15.24), (12.192, 18.288)}
    for b in db.scalars(select(Brief).where(Brief.org_id == demo_org)):
        assert b.data["floors"] == 2
        assert len(list(db.scalars(select(DesignOption).where(DesignOption.brief_id == b.id)))) == 3


@pytest.mark.parametrize("sample", SAMPLES, ids=lambda s: s.name)
def test_every_sample_has_three_options_and_no_failed_checks(sample: object) -> None:
    b = brief_for(sample)  # type: ignore[arg-type]
    opts = generate(b, n=3)
    assert len(opts) == 3
    for o in opts:
        assert [c for c in run_checks(o, b, load_pack(b.rule_pack)) if c.result != "pass"] == []


def test_every_role_can_log_in_and_open_a_sample_project(client: TestClient, demo_org: uuid.UUID) -> None:
    for role, (email, _) in DEMO_USERS.items():
        c = TestClient(client.app)
        assert c.post("/api/v1/auth/login", json={"email": email, "password": PW}).status_code == 200, role
        assert c.get("/api/v1/me").json()["role"] == role
        assert c.get("/api/v1/demo").json() == {"demo": True}
        projects = c.get("/api/v1/projects").json()
        assert len(projects) == 3
        brief = c.get(f"/api/v1/projects/{projects[0]['id']}/briefs").json()[0]
        assert c.get(f"/api/v1/options/{brief['options'][0]['id']}").status_code == 200


def test_other_organisations_are_not_demo(client: TestClient, db: Session) -> None:
    foreign_org(db)
    c = TestClient(client.app)
    email = db.scalars(select(User).order_by(User.created_at.desc())).first()
    assert email is not None
    assert c.post("/api/v1/auth/login", json={"email": email.email, "password": PW}).status_code == 200
    assert c.get("/api/v1/demo").json() == {"demo": False}


def test_seed_is_idempotent(db: Session, demo_org: uuid.UUID) -> None:
    before = snapshot(db, demo_org)
    assert seed(db, PW) is None
    assert snapshot(db, demo_org) == before
    assert (
        db.scalar(select(func.count()).select_from(Organization).where(Organization.name == DEMO_ORG_NAME))
        == 1
    )


def test_reset_restores_seeded_state_and_is_idempotent(db: Session, demo_org: uuid.UUID) -> None:
    before = snapshot(db, demo_org)
    db.scalars(select(Project).where(Project.org_id == demo_org)).first().name = "Renamed"  # type: ignore[union-attr]
    db.add(Project(org_id=demo_org, name="Added in demo", created_by=db.scalars(select(User)).first().id))  # type: ignore[union-attr]
    viewer = db.scalar(select(User).where(User.email == DEMO_USERS["viewer"][0]))
    assert viewer is not None
    db.scalar(select(Membership).where(Membership.user_id == viewer.id)).role = "admin"  # type: ignore[union-attr]
    db.commit()
    assert snapshot(db, demo_org) != before
    reset(db, password=PW)
    again = snapshot(db, demo_org)
    assert [m for m in again["members"]] == [m for m in before["members"]]  # type: ignore[attr-defined]
    assert again["projects"] == before["projects"] and again["options"] == before["options"]
    reset(db, password=PW)
    assert snapshot(db, demo_org) == again


def add_pilot_rows(db: Session, org_id: uuid.UUID) -> None:
    """One feedback entry (about an option), one usage event and one idempotency key in this organisation."""
    user = db.scalar(select(User).join(Membership).where(Membership.org_id == org_id))
    project = db.scalars(select(Project).where(Project.org_id == org_id)).first()
    option = db.scalars(select(DesignOption).where(DesignOption.org_id == org_id)).first()
    assert user is not None and project is not None
    db.add(
        PilotFeedback(
            org_id=org_id,
            project_id=project.id,
            option_id=option.id if option else None,
            user_id=user.id,
            area="layout",
            would_use="yes",
            estimate_close="yes",
            comment="sample",
            app_version="0",
        )
    )
    db.add(UsageEvent(org_id=org_id, user_id=user.id, project_id=project.id, kind="option_opened"))
    db.add(
        IdempotencyKey(
            org_id=org_id, key=uuid.uuid4().hex, request_fingerprint="x" * 64, response={}, status_code=201
        )
    )
    db.commit()


def test_reset_succeeds_with_pilot_feedback_events_and_idempotency_keys(
    db: Session, demo_org: uuid.UUID
) -> None:
    before = snapshot(db, demo_org)
    add_pilot_rows(db, demo_org)
    assert snapshot(db, demo_org) != before
    reset(db, password=PW)  # used to fail: usage_events_project_id_fkey
    assert snapshot(db, demo_org) == before


def test_reset_touches_nothing_outside_the_demo_org(db: Session, demo_org: uuid.UUID) -> None:
    other = foreign_org(db)
    c_user = db.scalar(select(User).join(Membership).where(Membership.org_id == other))
    assert c_user is not None
    db.add(Project(org_id=other, name="Theirs", created_by=c_user.id))
    db.commit()
    add_pilot_rows(db, other)
    add_pilot_rows(db, demo_org)
    before = snapshot(db, other)
    hash_before = c_user.password_hash
    reset(db, password=PW)
    db.expire_all()
    assert snapshot(db, other) == before
    assert db.get(User, c_user.id).password_hash == hash_before  # type: ignore[union-attr]


def test_reset_refuses_organisations_the_seed_did_not_create(db: Session, demo_org: uuid.UUID) -> None:
    other = foreign_org(db)
    before = snapshot(db, other)
    with pytest.raises(DemoError):
        reset(db, other)
    assert snapshot(db, other) == before
    with pytest.raises(DemoError):
        reset(db, uuid.uuid4())
    # Same name as the demo organisation, but no seed marker: still refused and untouched.
    fake = Organization(name=DEMO_ORG_NAME)
    db.add(fake)
    db.commit()
    try:
        with pytest.raises(DemoError):
            reset(db, fake.id)
    finally:
        db.delete(fake)
        db.commit()


def test_password_rules() -> None:
    assert resolve_password({}) is None
    assert resolve_password({"ARCHMIND_DEMO_PASSWORD": "x" * 12}) == "x" * 12
    with pytest.raises(DemoError):
        resolve_password({"ARCHMIND_DEMO_PASSWORD": "short"})
