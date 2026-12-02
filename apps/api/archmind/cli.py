"""Bootstrap commands. Usage: python -m archmind.cli create-admin ORG EMAIL NAME
(password read from ARCHMIND_ADMIN_PASSWORD or prompted; never passed on the command line),
or: python -m archmind.cli demo-seed | demo-reset [ORG_ID]
(demo passwords from ARCHMIND_DEMO_PASSWORD, else generated and printed once)."""

import getpass
import os
import sys
import uuid

from pydantic import EmailStr, TypeAdapter, ValidationError
from sqlalchemy import select

from archmind.db import session_factory
from archmind.demo import DemoError, reset, resolve_password, seed
from archmind.models import Membership, Organization, User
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


if __name__ == "__main__":
    if len(sys.argv) == 5 and sys.argv[1] == "create-admin":
        create_admin(*sys.argv[2:])
    elif sys.argv[1:2] == ["demo-seed"] and len(sys.argv) == 2:
        demo("demo-seed", None)
    elif sys.argv[1:2] == ["demo-reset"] and len(sys.argv) <= 3:
        demo("demo-reset", sys.argv[2] if len(sys.argv) == 3 else None)
    else:
        sys.exit(__doc__)
