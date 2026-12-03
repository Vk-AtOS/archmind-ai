"""Operator commands.
python -m archmind.cli create-admin ORG EMAIL NAME
    (password read from ARCHMIND_ADMIN_PASSWORD or prompted; never passed on the command line)
python -m archmind.cli demo-seed | demo-reset [ORG_ID]
    (demo passwords from ARCHMIND_DEMO_PASSWORD, else generated and printed once)
python -m archmind.cli retention [--delete]
    lists projects past ARCHMIND_RETENTION_DAYS; removes them only with --delete (ARCH-94).
python -m archmind.cli purge-idempotency
    removes every expired Idempotency-Key row, all organisations (ARCH-195).
python -m archmind.cli knowledge-validate DIR
    checks every card under DIR; exit 1 and a file:line message per problem (ARCH-197).
python -m archmind.cli knowledge-ingest DIR [--allow-empty]
    validates, then makes the knowledge library equal DIR (adds, updates, removes). Safe to rerun."""

import getpass
import os
import sys
import uuid
from pathlib import Path

from pydantic import EmailStr, TypeAdapter, ValidationError
from sqlalchemy import select

from archmind.config import settings
from archmind.db import session_factory
from archmind.demo import DemoError, reset, resolve_password, seed
from archmind.idempotency import purge_expired
from archmind.knowledge.ingest import ingest_dir, validate_dir
from archmind.models import Membership, Organization, User
from archmind.retention import delete_project, due_projects, footprint
from archmind.security import audit, hash_password


def create_admin(org_name: str, email: str, name: str) -> None:
    # Same check as the login form: an address it would reject (e.g. a reserved .local domain)
    # must not be accepted here, or the admin can never sign in.
    try:
        email = TypeAdapter(EmailStr).validate_python(email)
    except ValidationError:
        sys.exit(f"{email!r} is not an address the login form accepts; use a real domain")
    password = os.environ.get("ARCHMIND_ADMIN_PASSWORD") or getpass.getpass("Admin password: ")
    if len(password) < 12:
        sys.exit("password must be at least 12 characters")
    with session_factory()() as db:
        if db.scalar(select(User).where(User.email == email.lower())):
            sys.exit(f"{email} already exists")
        org = Organization(name=org_name)
        user = User(email=email.lower(), name=name, password_hash=hash_password(password))
        db.add_all([org, user])
        db.flush()
        db.add(Membership(org_id=org.id, user_id=user.id, role="admin"))
        audit(db, "org.bootstrap", org.id, user.id, str(org.id))
        db.commit()
        print(f"created organisation {org.id} with admin {email}")


def _show(org_id: object, passwords: dict[str, str]) -> None:
    print(f"demo organisation {org_id}")
    for email, pw in passwords.items():
        print(f"  {email}  {pw}")
    if passwords:
        print("These passwords are shown once and are not stored anywhere else.")


def demo(command: str, org_arg: str | None) -> None:
    try:
        pw = resolve_password()
        with session_factory()() as db:
            if command == "demo-seed":
                made = seed(db, pw)
                if made is None:
                    print("demo organisation already exists; nothing changed (use demo-reset to restore it)")
                else:
                    _show(made.org_id, made.passwords)
            else:
                done = reset(db, uuid.UUID(org_arg) if org_arg else None, pw)
                _show(done.org_id, done.passwords)
                print("demo organisation restored to the seeded state")
    except (DemoError, ValueError) as e:
        sys.exit(f"refused: {e}")


def retention(delete: bool = False, days: int | None = None) -> int:
    """Print the projects past the retention period (ids and counts only, no names). Dry run unless
    delete is True. Returns how many projects were listed."""
    days = settings.retention_days if days is None else days
    if days <= 0:
        print("retention is off (ARCHMIND_RETENTION_DAYS=0): nothing is due")
        return 0
    with session_factory()() as db:
        due = due_projects(db, days)
        for pr, last in due:
            fp = footprint(db, pr.id)
            line = f"project {pr.id} org {pr.org_id} last activity {last:%Y-%m-%d} {fp.as_meta()}"
            if delete:
                delete_project(db, pr, None, reason="retention")
                db.commit()
                print("deleted", line)
            else:
                print("would delete", line)
        print(
            f"{len(due)} project(s) {'deleted' if delete else 'due; dry run, nothing removed (use --delete)'}"
        )
    return len(due)


def purge_idempotency() -> int:
    """Delete all expired stored idempotent responses. Returns how many were removed."""
    with session_factory()() as db:
        n = purge_expired(db)
        db.commit()
    print(f"{n} expired idempotency key(s) removed")
    return n


if __name__ == "__main__":
    args = sys.argv[1:]
    if len(args) == 4 and args[0] == "create-admin":
        create_admin(*args[1:])
    elif args == ["demo-seed"]:
        demo("demo-seed", None)
    elif args[:1] == ["demo-reset"] and len(args) <= 2:
        demo("demo-reset", args[1] if len(args) == 2 else None)
    elif args[:1] == ["retention"] and set(args[1:]) <= {"--delete"}:
        retention(delete="--delete" in args)
    elif args == ["purge-idempotency"]:
        purge_idempotency()
    elif len(args) == 2 and args[0] == "knowledge-validate":
        sys.exit(validate_dir(Path(args[1])))
    elif len(args) in (2, 3) and args[0] == "knowledge-ingest" and set(args[2:]) <= {"--allow-empty"}:
        sys.exit(ingest_dir(Path(args[1]), allow_empty="--allow-empty" in args))
    else:
        sys.exit(__doc__)
