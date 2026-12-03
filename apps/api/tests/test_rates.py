"""Private rate tables per organisation, chosen per project (ARCH-153)."""

import pytest
from fastapi.testclient import TestClient

from archmind.design.brief import DesignBrief
from archmind.design.estimate import estimate, load_rates, parse_rates
from archmind.design.layout import generate
from archmind.design.quantities import compute
from archmind.design.walls import openings
from tests.test_api import BRIEF, add_user, org_admin

ROWS = load_rates("sample-inr-v1").rates


def csv_text(factor: float = 2) -> str:
    return "\n".join(
        ["item_id,description,unit,rate"]
        + [f"{r.item_id},Partner {r.item_id},{r.unit},{r.rate * factor}" for r in ROWS]
    )


def body(**over: object) -> dict[str, object]:
    base = {"name": "Partner", "city": "Bengaluru", "source": "Builder quote", "effective_from": "2026-12-01"}
    return {**base, "csv": csv_text(), **over}


@pytest.mark.parametrize(
    ("change", "message"),
    [
        (lambda t: t.replace("item_id,description", "item,description"), "first line"),
        (lambda t: "\n".join(t.splitlines()[:-1]), "missing items: window_area"),
        (lambda t: t + "\n" + t.splitlines()[1], "appears twice"),
        (lambda t: t + "\ngold_taps,Taps,no,5", "unknown item"),
        (lambda t: t.replace(",m3,", ",m2,", 1), "priced per m3"),
        (lambda t: t.replace("13000", "nan"), "above 0"),
        (lambda t: t.replace("13000", "inf"), "above 0"),
        (lambda t: t.replace("13000", "-5"), "above 0"),
        (lambda t: t.replace("Partner masonry_volume", "=HYPERLINK(1)"), "must not start with"),
        (lambda t: t.replace("Partner masonry_volume,", ""), "expected 4 columns"),
    ],
)
def test_bad_files_are_refused_with_a_reason(change, message: str) -> None:  # type: ignore[no-untyped-def]
    text = change(csv_text())
    assert text != csv_text()
    with pytest.raises(ValueError, match=message):
        parse_rates(text, "INR")


def test_project_uses_its_own_rates_and_history_keeps_the_old_ones(client: TestClient) -> None:
    a, _ = org_admin(client)
    pr = a.post("/api/v1/projects", json={"name": "P"}).json()
    other = a.post("/api/v1/projects", json={"name": "Other"}).json()
    opt = a.post(f"/api/v1/projects/{pr['id']}/briefs", json=BRIEF).json()["options"][0]
    a.put("/api/v1/org/settings", json={"data_use_opt_in": True})
    actual = {"total": 1_000_000, "currency": "INR"}
    first = a.post(f"/api/v1/options/{opt['id']}/actual-costs", json=actual).json()
    assert first["rate_table"] == pr["rate_table"] == "sample-inr-v1"

    table = a.post("/api/v1/rate-tables", json=body())
    assert table.status_code == 201, table.text
    tid = table.json()["id"]
    assert table.json()["status"] == "partner-supplied"
    r = a.put(f"/api/v1/projects/{pr['id']}/rate-table", json={"rate_table": tid})
    assert r.status_code == 200 and r.json()["rate_table"] == tid

    est = a.get(f"/api/v1/options/{opt['id']}").json()["estimate"]
    assert est["total"] == pytest.approx(opt["estimate_total"] * 2, abs=1)
    assert est["rate_table"] == tid and est["rate_label"] == "Partner (Bengaluru, from 2026-12-01)"
    assert any("partner-supplied" in w for w in est["warnings"])
    listed = a.get(f"/api/v1/projects/{pr['id']}/briefs").json()[0]["options"][0]
    assert listed["estimate_total"] == est["total"]
    assert a.get(f"/api/v1/projects/{other['id']}").json()["rate_table"] == "sample-inr-v1"

    a.post(f"/api/v1/options/{opt['id']}/actual-costs", json=actual)
    costs = a.get(f"/api/v1/options/{opt['id']}/actual-costs").json()
    assert [c["rate_table"] for c in costs] == [tid, "sample-inr-v1"]
    assert costs[1]["estimate_total"] == first["estimate_total"]


def test_rate_tables_are_private_and_only_admins_upload(client: TestClient) -> None:
    assert client.get("/api/v1/rate-tables").status_code == 401
    a, _ = org_admin(client)
    tid = a.post("/api/v1/rate-tables", json=body()).json()["id"]
    b, _ = org_admin(client)
    assert [t["id"] for t in b.get("/api/v1/rate-tables").json()] == ["sample-inr-v1", "sample-inr-v0"]
    theirs = b.post("/api/v1/projects", json={"name": "B"}).json()
    url = f"/api/v1/projects/{theirs['id']}/rate-table"
    for bad in (tid, "00000000-0000-0000-0000-000000000000", "../sample-inr-v0", "nope"):
        r = b.put(url, json={"rate_table": bad})
        assert (r.status_code, r.json()["detail"]) == (422, "unknown rate table")
    mine = a.post("/api/v1/projects", json={"name": "A"}).json()
    assert b.put(f"/api/v1/projects/{mine['id']}/rate-table", json={"rate_table": tid}).status_code == 404
    for role in ("project_manager", "contributor", "reviewer", "viewer"):
        u = add_user(a, role)
        assert u.post("/api/v1/rate-tables", json=body()).status_code == 403
        r = u.put(f"/api/v1/projects/{mine['id']}/rate-table", json={"rate_table": tid})
        assert r.status_code == (200 if role == "project_manager" else 403)
    assert a.post("/api/v1/rate-tables", json=body(csv="x")).status_code == 422
    assert a.post("/api/v1/rate-tables", json=body(source="")).status_code == 422


def test_template_is_refused_blank_and_accepted_once_filled_in(client: TestClient) -> None:
    assert client.get("/api/v1/rate-tables/template.csv").status_code == 401
    a, _ = org_admin(client)
    blank = a.get("/api/v1/rate-tables/template.csv").text
    r = a.post("/api/v1/rate-tables", json=body(csv=blank))
    assert r.status_code == 422 and "above 0" in r.json()["detail"]
    head, *rows = blank.splitlines()
    filled = "\n".join([head, *(f"{x}123.5" for x in rows)])
    assert a.post("/api/v1/rate-tables", json=body(csv=filled)).status_code == 201


UNSAFE = [
    "=1+1",
    " =1+1",
    "Bricks;=1+1",
    "Bricks\t=1+1",
    "Bricks\r=1+1",
    "\uff1d1+1",
    "\uff0b1",
    "\uff0d1",
    "\uff201",
    "a\x00b",
]


@pytest.mark.parametrize("text", UNSAFE)
def test_text_a_spreadsheet_could_run_is_refused_at_upload(client: TestClient, text: str) -> None:
    """ARCH-170: only the first character of item descriptions was checked."""
    a, _ = org_admin(client)
    for field in ("name", "city", "source"):
        assert a.post("/api/v1/rate-tables", json=body(**{field: text})).status_code == 422, field
    quoted = csv_text().replace("Partner masonry_volume", f'"{text}"')
    assert a.post("/api/v1/rate-tables", json=body(csv=quoted)).status_code == 422
    assert [t["id"] for t in a.get("/api/v1/rate-tables").json()] == ["sample-inr-v1", "sample-inr-v0"]


def test_windows_are_priced_by_area() -> None:
    """ARCH-174: every window cost the same, whatever its size."""
    layout = generate(DesignBrief.model_validate(BRIEF))[0]
    q = compute(layout)
    area = sum(x.width * 1.2 for f in layout.floors for x in openings(f) if x.kind == "window")
    assert q.get("window_area").qty == pytest.approx(area, abs=0.001)
    est = estimate(q, load_rates("sample-inr-v1"))
    line = next(x for x in est.lines if x.item_id == "window_area")
    assert (line.unit, line.qty) == ("m2", q.get("window_area").qty)
    assert "window_count" not in {x.item_id for x in est.lines}
    assert not any("priced each" in w for w in est.warnings)


def test_older_tables_keep_their_prices_and_warn(client: TestClient) -> None:
    layout = generate(DesignBrief.model_validate(BRIEF))[0]
    q = compute(layout)
    est = estimate(q, load_rates("sample-inr-v0"))
    line = next(x for x in est.lines if x.item_id == "window_count")
    assert (line.rate, line.amount) == (11000, q.get("window_count").qty * 11000)
    assert any("windows are priced each" in w for w in est.warnings)

    a, _ = org_admin(client)
    old = csv_text().replace("window_area,Partner window_area,m2", "window_count,Windows,no")
    r = a.post("/api/v1/rate-tables", json=body(csv=old))
    assert r.status_code == 422 and "window_count" in r.json()["detail"]
    pr = a.post("/api/v1/projects", json={"name": "Old"}).json()
    assert pr["rate_table"] == "sample-inr-v1"  # new projects use the new table
    url = f"/api/v1/projects/{pr['id']}/rate-table"
    assert a.put(url, json={"rate_table": "sample-inr-v0"}).status_code == 200  # the old one still works
