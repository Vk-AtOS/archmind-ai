"""Pilot feedback and usage events (ARCH-109): validation, tenant isolation, admin-only reads, CSV safety."""

import csv
import io
from typing import Any

import pytest
from fastapi.testclient import TestClient

from archmind.csv_safe import safe_cell, to_csv
from archmind.events import KINDS
from tests.test_api import BRIEF, add_user, org_admin

GOOD = {"would_use": "yes", "estimate_close": "did_not_compare", "area": "estimate", "comment": "Looks fine"}


def setup_org(client: TestClient) -> tuple[TestClient, str, str]:
    a, _ = org_admin(client)
    pr = a.post("/api/v1/projects", json={"name": "P"}).json()
    br = a.post(f"/api/v1/projects/{pr['id']}/briefs", json=BRIEF).json()
    return a, pr["id"], br["options"][0]["id"]


def counts(c: TestClient) -> dict[str, int]:
    return {r["kind"]: r["count"] for r in c.get("/api/v1/pilot/event-counts").json()}


def test_feedback_is_stored_with_user_org_version_and_option(client: TestClient) -> None:
    a, pid, oid = setup_org(client)
    viewer = add_user(a, "viewer")  # any signed-in user may leave feedback
    r = viewer.post("/api/v1/pilot/feedback", json={**GOOD, "project_id": pid, "option_id": oid})
    assert r.status_code == 201, r.text
    row = a.get("/api/v1/pilot/feedback").json()[0]
    assert (row["user"], row["option_id"], row["area"]) == ("viewer", oid, "estimate")
    assert row["app_version"] and row["at"] and row["would_use"] == "yes"


@pytest.mark.parametrize(
    "patch",
    [
        {"would_use": "maybe"},
        {"estimate_close": "yes please"},
        {"area": "billing"},
        {"comment": "x" * 2001},
        {"would_use": None},
    ],
)
def test_feedback_validation_rejects_bad_answers(client: TestClient, patch: dict[str, Any]) -> None:
    a, pid, _ = setup_org(client)
    assert a.post("/api/v1/pilot/feedback", json={**GOOD, "project_id": pid, **patch}).status_code == 422


def test_feedback_needs_sign_in_json_and_a_project_that_is_yours(client: TestClient) -> None:
    a, pid, oid = setup_org(client)
    b, other_pid, other_oid = setup_org(client)
    anon = TestClient(client.app)
    assert anon.post("/api/v1/pilot/feedback", json={**GOOD, "project_id": pid}).status_code == 401
    assert b.post("/api/v1/pilot/feedback", json={**GOOD, "project_id": pid}).status_code == 404
    assert (
        b.post("/api/v1/pilot/feedback", json={**GOOD, "project_id": other_pid, "option_id": oid}).status_code
        == 404
    )
    # an option of the same organisation but another project is refused too
    pr2 = a.post("/api/v1/projects", json={"name": "Q"}).json()["id"]
    assert (
        a.post("/api/v1/pilot/feedback", json={**GOOD, "project_id": pr2, "option_id": oid}).status_code
        == 422
    )
    assert other_oid != oid


def test_tenants_cannot_read_each_others_feedback_or_events(client: TestClient) -> None:
    a, pid, oid = setup_org(client)
    b, _, _ = setup_org(client)
    assert (
        a.post("/api/v1/pilot/feedback", json={**GOOD, "project_id": pid, "comment": "secret-a"}).status_code
        == 201
    )
    assert a.get(f"/api/v1/options/{oid}").status_code == 200
    assert b.get("/api/v1/pilot/feedback").json() == []
    assert "secret-a" not in b.get("/api/v1/pilot/feedback.csv").text
    assert counts(b)["option_opened"] == 0 and counts(a)["option_opened"] == 1
    rows = list(csv.reader(io.StringIO(b.get("/api/v1/pilot/event-counts.csv").text)))
    assert len(rows) == len(KINDS) + 1
    assert {r[1]: r[2] for r in rows[1:]}["option_opened"] == "0"  # b only has its own events
    # b cannot record an event against a's option
    assert b.post("/api/v1/pilot/events", json={"kind": "checks_viewed", "option_id": oid}).status_code == 404


def test_only_admins_read_feedback_and_counts(client: TestClient) -> None:
    a, pid, _ = setup_org(client)
    for role in ("project_manager", "reviewer", "contributor", "viewer"):
        u = add_user(a, role)
        for path in ("feedback", "feedback.csv", "event-counts", "event-counts.csv"):
            assert u.get(f"/api/v1/pilot/{path}").status_code == 403, (role, path)
    assert TestClient(client.app).get("/api/v1/pilot/feedback").status_code == 401


def test_main_steps_are_counted(client: TestClient) -> None:
    a, pid, oid = setup_org(client)
    assert counts(a) == {**dict.fromkeys(KINDS, 0), "brief_created": 1, "options_generated": 1}
    a.get(f"/api/v1/options/{oid}")
    for kind in ("checks_viewed", "estimate_exported", "report_exported"):
        assert a.post("/api/v1/pilot/events", json={"kind": kind, "option_id": oid}).status_code == 204
    assert all(
        v == 1 for k, v in counts(a).items() if k not in ("option_edited", "assistant_asked")
    )  # none made here
    # only the fixed client steps are accepted, and nothing but a kind and an option is read
    assert a.post("/api/v1/pilot/events", json={"kind": "option_opened", "option_id": oid}).status_code == 422
    assert a.post("/api/v1/pilot/events", json={"kind": "brief_created", "option_id": oid}).status_code == 422


def test_events_hold_no_free_text() -> None:
    from archmind.models import UsageEvent

    assert {c.name for c in UsageEvent.__table__.columns} == {
        "id",
        "org_id",
        "user_id",
        "project_id",
        "kind",
        "at",
    }


EVIL = [
    "=1+1",
    " =1+1",
    "+1",
    "-1",
    "@x",
    "＝1+1",
    "＋1",
    "－1",
    "＠x",
    '"=1+1',
    "a;=1+1",
    "a\t=1+1",
    "a\n=1+1",
    "a\r=1+1",
]


@pytest.mark.parametrize("text", EVIL)
def test_csv_cells_cannot_be_formulas(text: str) -> None:
    out = to_csv(["h"], [[text]])
    for cell in [c for row in csv.reader(io.StringIO(out)) for c in row][1:]:
        assert not cell.lstrip(" \"'\t").startswith(
            ("=", "+", "-", "@", "＝", "＋", "－", "＠")
        ) or cell.startswith("'")
    assert ";" not in out and "\t" not in out and "\r" not in out
    assert out.count("\n") == 2  # header and one row: embedded line breaks are gone


def test_csv_keeps_numbers_and_quotes_and_marks_formula_text() -> None:
    assert safe_cell(-5) == "-5" and safe_cell(12.5) == "12.5"
    assert safe_cell("=SUM(A1)") == "'=SUM(A1)"
    assert safe_cell('say "hi"') == 'say "hi"'
    assert to_csv(["a", "b"], [['say "hi"', 3]]) == '"a","b"\n"say ""hi""","3"\n'


def test_exported_feedback_csv_is_formula_safe(client: TestClient) -> None:
    a, pid, _ = setup_org(client)
    body = {**GOOD, "project_id": pid, "comment": '=HYPERLINK("http://x")'}
    assert a.post("/api/v1/pilot/feedback", json=body).status_code == 201
    r = a.get("/api/v1/pilot/feedback.csv")
    assert r.headers["content-type"].startswith("text/csv")
    rows = list(csv.reader(io.StringIO(r.text)))
    assert rows[0][-1] == "comment" and rows[1][-1].startswith("'=HYPERLINK")


def test_feedback_times_carry_an_explicit_utc_marker(client: TestClient) -> None:
    """ARCH-194: a naive timestamp is read as local time by browsers and spreadsheets, so the API says UTC."""
    a, pid, _ = setup_org(client)
    assert a.post("/api/v1/pilot/feedback", json={**GOOD, "project_id": pid}).status_code == 201
    stamp = a.get("/api/v1/pilot/feedback").json()[0]["at"]
    assert stamp.endswith("+00:00") or stamp.endswith("Z")
    row = list(csv.reader(io.StringIO(a.get("/api/v1/pilot/feedback.csv").text)))[1]
    assert row[0] == stamp
