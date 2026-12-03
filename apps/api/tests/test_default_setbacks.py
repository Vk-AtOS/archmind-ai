"""ARCH-196: setbacks left empty come from the rule pack for the entered plot, so a brief gets options."""

import pytest
from fastapi.testclient import TestClient

from archmind.design.rules import load_pack
from archmind.design.setbacks import pack_setbacks
from tests.test_api import org_admin

FT = 0.3048
PACK = "bengaluru-residential-v0"
SIZES = [(30, 40), (30, 50), (40, 60)]


def _rooms(bedrooms: int) -> list[dict[str, object]]:
    return [
        {"type": "living"},
        {"type": "kitchen"},
        {"type": "dining"},
        {"type": "bedroom", "count": bedrooms},
        {"type": "bathroom", "count": 2},
    ]


def _brief(w_ft: int, d_ft: int, bedrooms: int, **extra: object) -> dict[str, object]:
    return {
        "plot_width_m": round(w_ft * FT, 3),
        "plot_depth_m": round(d_ft * FT, 3),
        "floors": 2,
        "rooms": _rooms(bedrooms),
        **extra,
    }


def _project(c: TestClient, pack: str = PACK) -> str:
    r = c.post("/api/v1/projects", json={"name": "P", "rule_pack": pack})
    assert r.status_code == 201, r.text
    return str(r.json()["id"])


@pytest.mark.parametrize(
    ("w", "d", "expected"),
    [
        (30, 40, (0.9, 0.7, 0.7, 0.0)),  # 111 m2: Table 8 row 2, a gap on one side only
        (30, 50, (0.9, 0.7, 0.7, 0.0)),  # 139 m2: row 2
        (40, 60, (1.0, 0.8, 0.8, 0.8)),  # 223 m2: row 3, both sides
    ],
)
def test_pack_setbacks_for_the_common_plots(w: int, d: int, expected: tuple[float, ...]) -> None:
    s = pack_setbacks(load_pack(PACK), w * FT, d * FT)
    assert s is not None
    assert (s.front, s.rear, s.left, s.right) == pytest.approx(expected)


def test_a_plot_no_rule_covers_has_no_pack_setbacks() -> None:
    assert pack_setbacks(load_pack(PACK), 60, 70) is None  # above 4,000 m2


@pytest.mark.parametrize(("w", "d"), SIZES)
@pytest.mark.parametrize("bedrooms", [1, 2, 3])
def test_brief_without_setbacks_gets_options(client: TestClient, w: int, d: int, bedrooms: int) -> None:
    c, _ = org_admin(client)
    r = c.post(f"/api/v1/projects/{_project(c)}/briefs", json=_brief(w, d, bedrooms))
    assert r.status_code == 201, r.text
    out = r.json()
    assert len(out["options"]) == 3
    used = out["data"]["setbacks"]
    assert used["front"] >= 0.9 and used["rear"] >= 0.7  # the pack's minimum, stored with the brief
    detail = c.get(f"/api/v1/options/{out['options'][0]['id']}").json()
    setback_checks = [x for x in detail["checks"] if x["rule_id"].startswith("setback.")]
    assert setback_checks and all(x["result"] == "pass" for x in setback_checks)


def test_null_or_partial_setbacks_are_filled_from_the_pack(client: TestClient) -> None:
    c, _ = org_admin(client)
    pid = _project(c)
    r = c.post(f"/api/v1/projects/{pid}/briefs", json=_brief(30, 40, 2, setbacks=None))
    assert r.status_code == 201, r.text
    assert r.json()["data"]["setbacks"]["front"] == pytest.approx(0.9)
    r = c.post(f"/api/v1/projects/{pid}/briefs", json=_brief(30, 40, 2, setbacks={"front": 1.5}))
    assert r.status_code == 201, r.text
    got = r.json()["data"]["setbacks"]  # what the user typed stays; the rest comes from the pack
    assert got["front"] == 1.5 and got["rear"] == pytest.approx(0.7) and got["left"] == pytest.approx(0.7)


def test_setbacks_typed_by_the_user_are_used_as_typed(client: TestClient) -> None:
    c, _ = org_admin(client)
    sb = {"front": 0.9, "rear": 0.7, "left": 0.7, "right": 0.0}
    r = c.post(f"/api/v1/projects/{_project(c)}/briefs", json=_brief(30, 40, 2, setbacks=sb))
    assert r.status_code == 201 and r.json()["data"]["setbacks"] == sb


def test_default_setbacks_endpoint(client: TestClient) -> None:
    c, _ = org_admin(client)
    pid = _project(c)
    plot = {"plot_width_m": 9.144, "plot_depth_m": 12.192}
    r = c.get(f"/api/v1/projects/{pid}/default-setbacks", params=plot)
    assert r.status_code == 200
    assert r.json() == {"front": 0.9, "rear": 0.7, "left": 0.7, "right": 0.0, "source": PACK}
    generic = _project(c, "generic-metric-v0")
    r = c.get(f"/api/v1/projects/{generic}/default-setbacks", params=plot)
    assert [r.json()[k] for k in ("front", "rear", "left", "right")] == [3.0, 1.5, 1.0, 1.0]
    assert c.get(f"/api/v1/projects/{pid}/default-setbacks").status_code == 422
    r = c.get(f"/api/v1/projects/{pid}/default-setbacks", params={"plot_width_m": 60, "plot_depth_m": 70})
    assert r.status_code == 422 and "setback" in r.json()["detail"].lower()


def test_refusal_says_which_input_to_change(client: TestClient) -> None:
    c, _ = org_admin(client)
    pid = _project(c)
    big = {"front": 3, "rear": 1.5, "left": 1, "right": 1}
    r = c.post(f"/api/v1/projects/{pid}/briefs", json=_brief(30, 40, 2, setbacks=big))
    assert r.status_code == 422
    msg = r.json()["detail"]
    assert "setbacks" in msg and "0.9" in msg and "0.7" in msg  # names the field and the pack's own figures
    r = c.post(f"/api/v1/projects/{pid}/briefs", json=_brief(30, 40, 3, floors=1))
    assert r.status_code == 422
    assert "bedrooms" in str(r.json()["detail"])  # too many rooms for one floor: says what to reduce
    r = c.post(f"/api/v1/projects/{pid}/briefs", json=_brief(30, 50, 3, floors=1))
    assert r.status_code == 422
    msg = r.json()["detail"]
    assert isinstance(msg, str) and "bedrooms" in msg and "Ground + first" in msg and "0.9" not in msg
