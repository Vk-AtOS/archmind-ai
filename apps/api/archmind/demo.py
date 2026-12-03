"""Pilot demo organisation (ARCH-105, ARCH-107): seed it, and restore it to the seeded state.

No schema change: an organisation counts as the demo one only if its name is DEMO_ORG_NAME *and* the
application itself wrote a `demo.seed` audit event for it carrying DEMO_MARKER. Reset refuses anything else,
and every delete is filtered by that organisation's id. All data here is sample data."""

import logging
import os
import secrets
import uuid
from dataclasses import dataclass, field

from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from archmind.design.brief import DesignBrief
from archmind.design.layout import generate
from archmind.models import (
    ActualCost,
    AssistantMessage,
    AuditEvent,
    AuthSession,
    Brief,
    DesignOption,
    IdempotencyKey,
    LayoutRating,
    Membership,
    OptionInterior,
    Organization,
    OrgRateTable,
    PilotFeedback,
    Project,
    UsageEvent,
    User,
)
from archmind.security import audit, hash_password

logger = logging.getLogger(__name__)

DEMO_ORG_NAME = "ArchMind Demo (sample data)"
DEMO_MARKER = "archmind-demo-v1"
PACK = "bengaluru-residential-v0"
FT = 0.3048
MIN_PASSWORD = 12

# role -> (email, display name). example.com: the login form rejects reserved domains such as .local.
DEMO_USERS: dict[str, tuple[str, str]] = {
    "admin": ("demo-admin@example.com", "Demo Admin"),
    "project_manager": ("demo-manager@example.com", "Demo Project Manager"),
    "reviewer": ("demo-reviewer@example.com", "Demo Reviewer"),
    "contributor": ("demo-contributor@example.com", "Demo Contributor"),
    "viewer": ("demo-viewer@example.com", "Demo Viewer"),
}


@dataclass(frozen=True)
class Sample:
    name: str
    width_ft: int
    depth_ft: int
    setbacks_m: tuple[float, float, float, float]  # front, rear, left, right
    bedrooms: int
    dining: bool


# Plot sizes that generate three options today (tests/test_demo.py checks it).
SAMPLES = (
    Sample("Sample: 30x40 ft, 2 bedrooms", 30, 40, (0.9, 0.7, 0.7, 0.0), 2, False),
    Sample("Sample: 30x50 ft, 3 bedrooms", 30, 50, (0.9, 0.7, 0.7, 0.0), 3, False),
    Sample("Sample: 40x60 ft, 3 bedrooms", 40, 60, (1.0, 0.8, 0.8, 0.8), 3, True),
)


class DemoError(Exception):
    """A refusal the CLI shows to the person running it."""


@dataclass
class Result:
    org_id: uuid.UUID
    passwords: dict[str, str] = field(default_factory=dict)  # only for users given a new password


def brief_for(s: Sample) -> DesignBrief:
    rooms: list[dict[str, object]] = [
        {"type": "living"},
        {"type": "kitchen"},
        {"type": "bedroom", "count": s.bedrooms},
        {"type": "bathroom", "count": 2},
    ]
    if s.dining:
        rooms.append({"type": "dining"})
    front, rear, left, right = s.setbacks_m
    return DesignBrief.model_validate(
        {
            "plot_width_m": round(s.width_ft * FT, 3),
            "plot_depth_m": round(s.depth_ft * FT, 3),
            "setbacks": {"front": front, "rear": rear, "left": left, "right": right},
            "floors": 2,
            "rooms": rooms,
            "rule_pack": PACK,
        }
    )


def is_demo_org(db: Session, org_id: uuid.UUID) -> bool:
    org = db.get(Organization, org_id)
    if org is None or org.name != DEMO_ORG_NAME:
        return False
    events = db.scalars(
        select(AuditEvent).where(AuditEvent.org_id == org_id, AuditEvent.action == "demo.seed")
    )
    return any(e.meta.get("marker") == DEMO_MARKER for e in events)


def is_sample_project(db: Session, org_id: uuid.UUID, project_id: uuid.UUID) -> bool:
    """A project the seed made. The app writes a `project.create` audit event for every project a person
    creates and the seed writes none, so that event's absence is what marks a sample (no schema change)."""
    if not is_demo_org(db, org_id):
        return False
    made_in_app = db.scalar(
        select(AuditEvent.id).where(
            AuditEvent.org_id == org_id,
            AuditEvent.action == "project.create",
            AuditEvent.target == str(project_id),
        )
    )
    return made_in_app is None


def find_demo_org(db: Session) -> Organization | None:
    orgs = db.scalars(select(Organization).where(Organization.name == DEMO_ORG_NAME))
    return next((o for o in orgs if is_demo_org(db, o.id)), None)


def resolve_password(env: dict[str, str] | None = None) -> str | None:
    """The password from ARCHMIND_DEMO_PASSWORD, or None to generate one per user."""
    pw = (env if env is not None else os.environ).get("ARCHMIND_DEMO_PASSWORD")
    if pw is not None and 0 < len(pw) < MIN_PASSWORD:
        raise DemoError(f"ARCHMIND_DEMO_PASSWORD must be at least {MIN_PASSWORD} characters")
    return pw or None


def _add_samples(db: Session, org_id: uuid.UUID, admin_id: uuid.UUID) -> None:
    for s in SAMPLES:
        brief = brief_for(s)
        layouts = generate(brief, n=3)
        if len(layouts) != 3:
            raise DemoError(f"{s.name}: expected 3 options, got {len(layouts)}")
        pr = Project(
            org_id=org_id, name=s.name, location="Bengaluru (sample)", rule_pack=PACK, created_by=admin_id
        )
        db.add(pr)
        db.flush()
        b = Brief(org_id=org_id, project_id=pr.id, data=brief.model_dump(), created_by=admin_id)
        db.add(b)
        db.flush()
        for lo in layouts:
            db.add(
                DesignOption(
                    org_id=org_id,
                    brief_id=b.id,
                    label=lo.id,
                    layout=lo.model_dump(mode="json"),
                    score=lo.score.total if lo.score else 0.0,
                    generator_version=lo.generator_version,
                )
            )
        db.flush()


def _new_user(db: Session, org_id: uuid.UUID, role: str, password: str | None, result: Result) -> uuid.UUID:
    email, name = DEMO_USERS[role]
    pw = password or secrets.token_urlsafe(16)
    if not password:
        result.passwords[email] = pw
    u = User(email=email, name=name, password_hash=hash_password(pw))
    db.add(u)
    db.flush()
    db.add(Membership(org_id=org_id, user_id=u.id, role=role))
    return u.id


def seed(db: Session, password: str | None = None) -> Result | None:
    """Create the demo organisation. Returns None, changing nothing, if it already exists."""
    if find_demo_org(db) is not None:
        return None
    if db.scalar(select(Organization.id).where(Organization.name == DEMO_ORG_NAME)):
        raise DemoError("an organisation with the demo name exists but was not created by the seed")
    emails = [e for e, _ in DEMO_USERS.values()]
    if db.scalar(select(User.id).where(User.email.in_(emails))):
        raise DemoError("a demo e-mail address is already used by an account outside the demo organisation")
    org = Organization(name=DEMO_ORG_NAME)
    db.add(org)
    db.flush()
    result = Result(org_id=org.id)
    admin_id = uuid.UUID(int=0)
    for role in DEMO_USERS:
        uid = _new_user(db, org.id, role, password, result)
        if role == "admin":
            admin_id = uid
    _add_samples(db, org.id, admin_id)
    audit(db, "demo.seed", org.id, admin_id, str(org.id), marker=DEMO_MARKER)
    db.commit()
    return result


def reset(db: Session, org_id: uuid.UUID | None = None, password: str | None = None) -> Result:
    """Restore the demo organisation to the seeded state. Refuses any organisation the seed did not create."""
    if org_id is None:
        org = find_demo_org(db)
        if org is None:
            raise DemoError("no demo organisation found; run demo-seed first")
    else:
        org = db.get(Organization, org_id)
        if org is None or not is_demo_org(db, org.id):
            raise DemoError("that organisation was not created by the demo seed; refusing to reset it")
    oid = org.id
    option_ids = select(DesignOption.id).where(DesignOption.org_id == oid)
    # Dependants first; every statement is limited to this organisation.
    # Pilot feedback and events point at projects and options (ARCH-109); idempotency keys at the org.
    db.execute(delete(PilotFeedback).where(PilotFeedback.org_id == oid))
    db.execute(delete(UsageEvent).where(UsageEvent.org_id == oid))
    db.execute(delete(IdempotencyKey).where(IdempotencyKey.org_id == oid))
    db.execute(delete(OptionInterior).where(OptionInterior.org_id == oid))
    db.execute(delete(AssistantMessage).where(AssistantMessage.org_id == oid))  # chat sidebar (ARCH-201)
    db.execute(delete(LayoutRating).where(LayoutRating.org_id == oid, LayoutRating.option_id.in_(option_ids)))
    db.execute(delete(ActualCost).where(ActualCost.org_id == oid, ActualCost.option_id.in_(option_ids)))
    db.execute(delete(DesignOption).where(DesignOption.org_id == oid))
    db.execute(delete(Brief).where(Brief.org_id == oid))
    db.execute(delete(Project).where(Project.org_id == oid))
    db.execute(delete(OrgRateTable).where(OrgRateTable.org_id == oid))
    db.execute(delete(AuthSession).where(AuthSession.org_id == oid))
    result = Result(org_id=oid)
    wanted = {email: (role, name) for role, (email, name) in DEMO_USERS.items()}
    members = db.execute(
        select(Membership, User).join(User, User.id == Membership.user_id).where(Membership.org_id == oid)
    ).all()
    seen: set[str] = set()
    admin_id: uuid.UUID | None = None
    for m, u in members:
        if u.email not in wanted:  # added in the app: deactivate the account and drop it from the demo
            u.active = False
            db.delete(m)
            logger.info("demo reset: removed extra member %s", u.id)
            continue
        role, name = wanted[u.email]
        seen.add(u.email)
        m.role, u.name, u.active = role, name, True
        if password:
            u.password_hash = hash_password(password)
        if role == "admin":
            admin_id = u.id
    for role, (email, _) in DEMO_USERS.items():
        if email in seen:
            continue
        if db.scalar(select(User.id).where(User.email == email)):
            raise DemoError(f"{email} belongs to an account outside the demo organisation")
        uid = _new_user(db, oid, role, password, result)
        if role == "admin":
            admin_id = uid
    if admin_id is None:
        raise DemoError("demo administrator missing")
    _add_samples(db, oid, admin_id)
    audit(db, "demo.reset", oid, admin_id, str(oid), marker=DEMO_MARKER)
    db.commit()
    return result
