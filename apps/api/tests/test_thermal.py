"""Indicative thermal model (ARCH-199): hand-calculated cases, monotonic checks, a 1 mm move, the API."""

from functools import lru_cache

import pytest
from fastapi.testclient import TestClient

from archmind.design.brief import DesignBrief
from archmind.design.geometry import EXT_THICKNESS, STOREY_HEIGHT
from archmind.design.layout import LayoutOption, generate
from archmind.design.quantities import compute
from archmind.design.thermal import assess, balance, compare
from archmind.design.thermal.data import CONSTRUCTIONS, FIGURES, ROOF_OPTIONS, SOURCES
from archmind.design.thermal.schema import COMPASS, Takeoff
from archmind.design.thermal.solar import vertical_and_horizontal
from archmind.design.thermal.takeoff import facing, take_off
from archmind.design.walls import DOOR_W_DEFAULT, openings, walls
from tests.test_api import BRIEF, add_user, org_admin


@lru_cache(maxsize=1)
def _house() -> tuple[LayoutOption, DesignBrief]:
    brief = DesignBrief.model_validate(BRIEF)
    return generate(brief)[0], brief


def _fig(i: str) -> float:
    v = FIGURES[i].value
    assert isinstance(v, float)
    return v


def _move_right_wall(o: LayoutOption, dm: float, levels: tuple[int, ...] = (0, 1)) -> LayoutOption:
    """Move the right external wall by dm metres on the given floors: the footprint and every rectangle
    that ends on that wall grow together, as a real design change would. Moving one floor only makes an
    overhang or a bigger terrace, and the roof area has a kink there."""
    d = o.model_dump()
    for level in levels:
        f = d["floors"][level]
        edge = f["footprint"]["x"] + f["footprint"]["w"]
        rects = [f["footprint"], f["corridor"], f["stair"], *[r["rect"] for r in f["rooms"]]]
        for r in rects:
            if r and abs(r["x"] + r["w"] - edge) < 1e-6:
                r["w"] += dm
    return LayoutOption.model_validate(d)


def test_u_values_are_calculated_from_layers() -> None:
    r = assess(*_house())
    c = {x.id: x for x in r.constructions}
    wall = 0.13 + 0.04 + 2 * 0.012 / 0.721 + EXT_THICKNESS / 0.850
    roof = 0.17 + 0.04 + 0.15 / 1.580 + 0.012 / 0.721
    floor = 0.17 + 0.04 + 0.100 / 1.740 + 1.0 / 2.0
    assert c["wall_brick_230"].u_w_m2k == pytest.approx(1 / wall, rel=1e-12)
    assert c["roof_rcc_bare"].u_w_m2k == pytest.approx(1 / roof, rel=1e-12)
    assert c["floor_concrete_ground"].u_w_m2k == pytest.approx(1 / floor, rel=1e-12)
    assert 2.0 < c["wall_brick_230"].u_w_m2k < 2.3  # plausible for plastered one-brick wall
    assert c["window_single_clear"].u_w_m2k == 5.8


def test_hand_calculated_single_room_box() -> None:
    """A box with round numbers: every expected value below is worked out from the equations, not by
    calling the model's own helpers."""
    t = Takeoff(
        wall_area_net_m2={"N": 10.0, "E": 10.0, "S": 8.0, "W": 10.0},
        wall_area_gross_m2={"N": 10.0, "E": 10.0, "S": 10.0, "W": 10.0},
        window_area_m2={"N": 0.0, "E": 0.0, "S": 2.0, "W": 0.0},
        door_area_m2={"N": 0.0, "E": 0.0, "S": 0.0, "W": 0.0},
        roof_area_m2=16.0,
        ground_floor_area_m2=16.0,
        floor_area_m2=16.0,
        heated_volume_m3=48.0,
        storey_height_m=3.0,
    )
    e = balance.Envelope(
        u_wall=2.0,
        u_window=5.0,
        u_door=2.5,
        u_roof=3.0,
        u_floor=1.0,
        alpha_wall=0.5,
        alpha_roof=0.7,
        r_se=0.04,
        g_window=0.8,
        frame_fraction=0.2,
        shading=0.5,
        ach=2.0,
        air_heat_capacity=0.33,
        gain_people_w_m2=1.0,
        gain_appliances_w_m2=3.0,
        days=[31.0] * 12,
        t_out=[20.0 + m for m in range(12)],
    )
    irr = {c: [100.0] * 12 for c in COMPASS} | {"H": [200.0] * 12}
    irr["S"] = [100.0 + 10 * m for m in range(12)]
    h, total, months, annual = balance.solve(t, e, irr)
    # losses: walls 2 x 38, window 5 x 2, roof 3 x 16, floor 1 x 16, ventilation 2 x 48 x 0.33
    want = {"walls": 76.0, "windows": 10.0, "doors": 0.0, "roof": 48.0, "floor": 16.0, "ventilation": 31.68}
    for k, v in want.items():
        assert h[k] == pytest.approx(v, rel=1e-12)  # type: ignore[index]
    assert total == pytest.approx(181.68, rel=1e-12)
    for m, r in enumerate(months):
        s = 100.0 + 10 * m
        win = s * 2.0 * 0.8 * (1 - 0.2) * 0.5
        walls_ = 2.0 * 0.5 * 0.04 * (100 * 10 + 100 * 10 + s * 8 + 100 * 10)
        roof = 3.0 * 16.0 * 0.7 * 0.04 * 200.0
        internal = 4.0 * 16.0
        assert r.gains_w["solar_windows"] == pytest.approx(win, rel=1e-12)
        assert r.gains_w["solar_walls"] == pytest.approx(walls_, rel=1e-12)
        assert r.gains_w["solar_roof"] == pytest.approx(roof, rel=1e-12)
        assert r.indoor_c == pytest.approx(20.0 + m + (win + walls_ + roof + internal) / 181.68, rel=1e-12)
    assert annual.indoor_mean_c == pytest.approx(sum(m.indoor_c for m in months) / 12, rel=1e-12)
    assert annual.gains_kwh["people"] == pytest.approx(16.0 * 372 * 24 / 1000, rel=1e-12)


def test_horizontal_irradiation_is_conserved_and_orientations_behave() -> None:
    t = lambda k: tuple(FIGURES[k].value)  # type: ignore[arg-type]  # noqa: E731
    irr = vertical_and_horizontal(
        _fig("latitude"),
        _fig("albedo"),
        _fig("solar_constant"),
        t("mean_day"),
        t("erbs_low"),
        t("erbs_high"),
        t("h_horizontal"),
    )
    for m, h in enumerate(t("h_horizontal")):
        assert irr["H"][m] * 24 / 1000 == pytest.approx(h, rel=1e-9)
        assert irr["E"][m] == pytest.approx(irr["W"][m], rel=1e-9)  # symmetric about the meridian
    assert irr["S"][11] > irr["N"][11]  # December: the sun is in the south at 13 N
    assert irr["N"][5] > irr["N"][11]  # June: the sun is north of the zenith, so north walls see more
    assert all(irr[c][m] > 0 for c in COMPASS for m in range(12))


def test_orientation_mapping_and_assumed_flag() -> None:
    assert facing("S") == {"front": "S", "rear": "N", "left": "W", "right": "E"}
    assert facing("N") == {"front": "N", "rear": "S", "left": "E", "right": "W"}
    assert facing("E") == {"front": "E", "rear": "W", "left": "S", "right": "N"}
    o, b = _house()
    assert assess(o, b).orientation.assumed is True
    assert assess(o, b, "E", orientation_given=True).orientation.assumed is False
    with pytest.raises(ValueError):
        assess(o, b, "X")


def test_takeoff_agrees_with_walls_and_quantities() -> None:
    o, _ = _house()
    t = take_off(o)
    for f in o.floors:
        ext = sum(w.length for w in walls(f) if w.external)
        fp = f.footprint
        assert ext == pytest.approx(2 * (fp.w + fp.d), abs=0.02)  # walls() snaps ends to 1 cm
    q = compute(o)
    assert sum(t.wall_area_gross_m2.values()) == pytest.approx(q.get("ext_wall_area").qty, abs=0.1)
    assert sum(t.window_area_m2.values()) == pytest.approx(q.get("window_area").qty, abs=0.01)
    assert t.storey_height_m == STOREY_HEIGHT
    inner = sum((f.footprint.w - EXT_THICKNESS) * (f.footprint.d - EXT_THICKNESS) for f in o.floors)
    assert t.heated_volume_m3 == pytest.approx(inner * STOREY_HEIGHT, rel=1e-12)
    # a front wall faces south by default, so all front-wall area is in S
    assert t.wall_area_gross_m2["S"] == pytest.approx(sum(f.footprint.w for f in o.floors) * STOREY_HEIGHT)


def test_more_sunny_side_window_raises_gains_and_insulation_lowers_roof_term() -> None:
    o, b = _house()
    base = assess(o, b)
    t = base.takeoff.model_copy(deep=True)
    t.window_area_m2["S"] += 2.0
    t.wall_area_net_m2["S"] -= 2.0
    e = balance.Envelope(
        u_wall=1.0,
        u_window=5.8,
        u_door=2.0,
        u_roof=1.0,
        u_floor=1.0,
        alpha_wall=0.5,
        alpha_roof=0.7,
        r_se=0.04,
        g_window=0.8,
        frame_fraction=0.2,
        shading=0.8,
        ach=2.0,
        air_heat_capacity=0.33,
        gain_people_w_m2=1.0,
        gain_appliances_w_m2=1.0,
        days=[30.0] * 12,
        t_out=[25.0] * 12,
    )
    irr = {m.month: m.irradiance_w_m2 for m in base.months}
    series = {k: [irr[i + 1][k] for i in range(12)] for k in (*COMPASS, "H")}
    t0 = base.takeoff
    g0 = balance.solve(t0, e, series)[2]
    g1 = balance.solve(t, e, series)[2]
    assert all(
        b_.gains_w["solar_windows"] > a_.gains_w["solar_windows"] for a_, b_ in zip(g0, g1, strict=True)
    )
    ins = assess(o, b, roof="roof_rcc_insulated")
    cool = assess(o, b, roof="roof_rcc_cool")
    assert ins.heat_loss_w_k["roof"] < base.heat_loss_w_k["roof"]
    assert ins.months[3].gains_w["solar_roof"] < base.months[3].gains_w["solar_roof"]
    assert cool.months[3].gains_w["solar_roof"] < base.months[3].gains_w["solar_roof"]
    assert cool.annual.indoor_mean_c < base.annual.indoor_mean_c


def test_one_millimetre_wall_move_is_small_signed_and_reproducible() -> None:
    """Expected order of magnitude: the house is ~8 m wide, so 1 mm is about 1e-4 of a dimension and the
    indoor mean moves by about 1e-5 K (1e-7 to 1e-3 is accepted).

    The sign comes from first principles. Indoor rise = Q / H, so adding dQ and dH changes it by
    (dQ - rise x dH) / H. Pushing the right wall out 1 mm on both floors adds wall, roof, floor and volume.
    Walls, floor and volume add loss with less gain per W/K than the house average; the extra roof strip
    adds more than average but is small. The net effect is a hair cooler, and the loop below checks it.
    """
    o, b = _house()
    a = assess(o, b)
    out = assess(_move_right_wall(o, 0.001), b)
    back = assess(_move_right_wall(o, -0.001), b)
    d = compare(a, out)
    assert -1e-3 < d.annual_indoor_mean_c < -1e-7
    assert d.heat_loss_total_w_k > 0  # more wall, roof and volume lose more heat
    assert d.values["takeoff.roof_area_m2"] > 0
    assert d.values["takeoff.window_area_m2.E"] == 0.0  # window sizes follow the room rectangles to 1 cm
    for m in range(12):  # first-order prediction of every month, from the deltas alone
        dq = d.values[f"months[{m}].gains_total_w"]
        want = (dq - a.months[m].rise_k * d.heat_loss_total_w_k) / a.heat_loss_total_w_k
        assert d.values[f"months[{m}].indoor_c"] == pytest.approx(want, rel=1e-3)
    d_back = compare(a, back)
    assert d_back.annual_indoor_mean_c > 0  # the other way round: warmer, same size to first order
    assert d_back.annual_indoor_mean_c == pytest.approx(-d.annual_indoor_mean_c, rel=1e-3)
    assert d == compare(a, assess(_move_right_wall(o, 0.001), b))  # reproducible: no randomness, no rounding
    assert any(v != round(v, 6) for v in d.values.values())  # full precision survives


def test_a_ledge_too_narrow_to_step_onto_gets_no_terrace_door() -> None:
    """ARCH-203. Moving only the ground floor wall out leaves a strip of roof beside the upper floor. A
    strip narrower than a door is a ledge, not a terrace: no door opens onto it, so the temperature
    difference grows with the move instead of jumping when the strip reaches 1 cm."""
    o, b = _house()
    a = assess(o, b)
    doors = [x.id for x in openings(o.floors[1]) if x.kind == "door"]
    per_mm = []
    for mm in (1, 5, 10, 20, 500):
        moved = _move_right_wall(o, mm / 1000, levels=(0,))
        assert [x.id for x in openings(moved.floors[1]) if x.kind == "door"] == doors, mm
        d = compare(a, assess(moved, b))
        assert d.values["takeoff.door_area_m2.E"] == 0.0
        per_mm.append(d.annual_indoor_mean_c / mm)
    assert all(v < 0 for v in per_mm)
    assert max(per_mm[:4]) / min(per_mm[:4]) == pytest.approx(1.0, rel=0.02)  # 1 to 20 mm: proportional
    wide = _move_right_wall(o, DOOR_W_DEFAULT + 0.1, levels=(0,))
    assert any(x.id == "F1-Terrace-D" for x in openings(wide.floors[1]))  # a real terrace keeps its door


def test_compare_is_antisymmetric() -> None:
    o, b = _house()
    x, y = assess(o, b), assess(o, b, "N", orientation_given=True)
    f, r = compare(x, y), compare(y, x)
    assert f.annual_indoor_mean_c == -r.annual_indoor_mean_c
    assert f.annual_indoor_mean_c != 0.0  # the orientation matters


def test_assumptions_are_complete_and_sourced() -> None:
    o, b = _house()
    seen: set[str] = set()
    for roof in ROOF_OPTIONS:
        r = assess(o, b, roof=roof)
        ids = {a.figure.id for a in r.assumptions}
        seen |= ids
        for a in r.assumptions:
            assert a.figure.source_id in SOURCES and a.source.id == a.figure.source_id
            assert a.figure.unit
            assert a.source.title
            assert a.figure.verified or a.figure.id in r.unverified_figures
        for c in r.constructions:
            for layer in c.layers:
                assert {layer.thickness_figure, layer.conductivity_figure} <= ids
        assert {s.id for s in r.sources} == {a.figure.source_id for a in r.assumptions}
    assert seen == set(FIGURES)  # no figure sits in the table unused, none is used unlisted
    assert all(FIGURES[f].source_id != "placeholder" or not FIGURES[f].verified for f in FIGURES)
    assert all(c in CONSTRUCTIONS for c in ROOF_OPTIONS)


def test_result_states_simplifications_and_label() -> None:
    r = assess(*_house())
    text = " ".join(r.simplifications).lower()
    for word in ("thermal mass", "utilisation", "night ventilation", "adjacent buildings", "single zone"):
        assert word in text
    assert "not a comfort, energy or code assessment" in r.label


def test_endpoint_scopes_by_organisation_and_role(client: TestClient) -> None:
    a, _ = org_admin(client)
    other, _ = org_admin(client)
    pr = a.post("/api/v1/projects", json={"name": "Thermal"}).json()
    opt = a.post(f"/api/v1/projects/{pr['id']}/briefs", json=BRIEF).json()["options"][0]["id"]
    url = f"/api/v1/options/{opt}/thermal"
    r = a.get(url)
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["orientation"] == {**body["orientation"], "front_faces": "S", "assumed": True}
    assert len(body["months"]) == 12 and body["assumptions"] and body["simplifications"]
    e = a.get(url, params={"front_faces": "E"}).json()
    assert e["orientation"]["assumed"] is False and e["orientation"]["front_faces"] == "E"
    assert e["annual"]["indoor_mean_c"] != body["annual"]["indoor_mean_c"]
    assert a.get(url, params={"front_faces": "Q"}).status_code == 422
    assert a.get(url, params={"roof": "gold"}).status_code == 422
    assert other.get(url).status_code == 404  # same answer as for a missing option: no existence leak
    assert TestClient(client.app).get(url).status_code == 401
    viewer = add_user(a, "viewer")
    assert viewer.get(url).status_code == 200  # any signed-in role of the organisation
