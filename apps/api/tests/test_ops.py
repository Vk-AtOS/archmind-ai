"""Audit visibility of failed logins (ARCH-188), readiness (ARCH-189), configuration traps (ARCH-190)."""

from fastapi.testclient import TestClient
from test_api import org_admin


def test_failed_login_is_audited_in_the_users_organisation_only(client: TestClient) -> None:
    a, email_a = org_admin(client)
    b, _ = org_admin(client)
    ghost = "nobody-here@example.com"
    c = TestClient(client.app, client=("192.0.2.50", 1))
    known = c.post("/api/v1/auth/login", json={"email": email_a, "password": "wrong-password"})
    unknown = c.post("/api/v1/auth/login", json={"email": ghost, "password": "wrong-password"})
    # The response must not reveal whether the e-mail exists.
    assert (known.status_code, known.json()) == (unknown.status_code, unknown.json())

    def failed(admin: TestClient) -> list[str]:
        return [e["target"] for e in admin.get("/api/v1/audit").json() if e["action"] == "auth.login_failed"]

    assert failed(a) == [email_a]
    assert failed(b) == []
