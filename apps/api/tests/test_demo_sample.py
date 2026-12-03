"""ARCH-196: the sample guide is for the seeded sample projects only, not for projects a user created."""

import uuid

from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from archmind.demo import DEMO_USERS, SAMPLES
from tests.test_api import org_admin
from tests.test_demo import PW, db, demo_org  # noqa: F401  (fixtures)


def _login(client: TestClient, role: str) -> TestClient:
    c = TestClient(client.app)
    assert (
        c.post("/api/v1/auth/login", json={"email": DEMO_USERS[role][0], "password": PW}).status_code == 200
    )
    return c


def test_only_seeded_samples_are_samples(client: TestClient, db: Session, demo_org: uuid.UUID) -> None:  # noqa: F811
    admin = _login(client, "admin")
    seeded = [p for p in admin.get("/api/v1/projects").json() if p["name"].startswith("Sample:")]
    assert len(seeded) == len(SAMPLES)
    for p in seeded:
        assert admin.get(f"/api/v1/projects/{p['id']}/sample").json() == {"sample": True}
    # A project made in the app is not a sample, even with a sample's name, and whoever made it.
    for role, name in (("admin", "My house"), ("project_manager", seeded[0]["name"])):
        made = _login(client, role).post(
            "/api/v1/projects", json={"name": name, "rule_pack": "bengaluru-residential-v0"}
        )
        assert made.status_code == 201, made.text
        assert admin.get(f"/api/v1/projects/{made.json()['id']}/sample").json() == {"sample": False}


def test_a_project_outside_the_demo_organisation_is_not_a_sample(client: TestClient) -> None:
    c, _ = org_admin(client)
    pid = c.post("/api/v1/projects", json={"name": "Mine"}).json()["id"]
    assert c.get(f"/api/v1/projects/{pid}/sample").json() == {"sample": False}
    assert c.get(f"/api/v1/projects/{uuid.uuid4()}/sample").status_code == 404
