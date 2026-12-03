import xml.etree.ElementTree as ET
from pathlib import Path

import ifcopenshell
import ifcopenshell.geom
import numpy as np
import pytest

from archmind.design.brief import DesignBrief
from archmind.design.checks import run_checks
from archmind.design.drawings import plan_svg, schedule
from archmind.design.estimate import RateTable, estimate, load_rates
from archmind.design.geometry import Rect
from archmind.design.ifc import build
from archmind.design.layout import Floor, LayoutOption, Room, generate
from archmind.design.quantities import compute
from archmind.design.rules import load_pack
from archmind.design.walls import stair_is_open, walls
from tests.test_design import BRIEFS


def tiny() -> LayoutOption:
    """6 x 4 m single floor: living 4 x 4 + kitchen 2 x 4, no corridor. Hand-checkable."""
    fp = Rect(x=1, y=3, w=6, d=4)
    rooms = [
        Room(
            id="F0-Living",
            type="living",
            name="Living",
            floor=0,
            rect=Rect(x=1, y=3, w=4, d=4),
            target_area_m2=16,
        ),
        Room(
            id="F0-Kitchen",
            type="kitchen",
            name="Kitchen",
            floor=0,
            rect=Rect(x=5, y=3, w=2, d=4),
            target_area_m2=8,
        ),
    ]
    return LayoutOption(
        id="tiny",
        seed=0,
        rule_pack="generic-metric-v0",
        plot=Rect(x=0, y=0, w=8, d=9),
        floors=[Floor(level=0, footprint=fp, corridor=None, stair=None, rooms=rooms)],
    )


def test_quantities_match_hand_calculation() -> None:
    q = compute(tiny())
    assert q.get("ext_wall_length").qty == 20.0  # perimeter 2 x (6 + 4)
    assert q.get("int_wall_length").qty == 4.0  # shared edge at x = 5
    assert q.get("ext_wall_area").qty == 60.0
    assert q.get("masonry_volume").qty == pytest.approx(20 * 3 * 0.23 + 4 * 3 * 0.115)
    assert q.get("built_up_area").qty == pytest.approx(6.23 * 4.23, abs=0.01)  # outer faces
    clear = (4 - 0.115 - 0.0575) * 3.77 + (2 - 0.0575 - 0.115) * 3.77  # between wall faces (ARCH-165)
    assert q.get("carpet_area").qty == pytest.approx(clear, abs=0.001)
    assert q.get("flooring_area").qty == pytest.approx(clear, abs=0.001)
    assert q.get("slab_area").qty == pytest.approx(6.23 * 4.23, abs=0.01)  # roof only
    assert q.get("door_count").qty == 1  # entrance; no corridor doors without a corridor
    assert q.get("window_count").qty == 6  # 3 external edges per room


def test_estimate_is_quantity_times_rate_and_labelled_sample() -> None:
    q = compute(tiny())
    table = load_rates("sample-inr-v0")
    est = estimate(q, table)
    assert est.total == pytest.approx(sum(q.get(r.item_id).qty * r.rate for r in table.rates), abs=0.01)
    assert est.currency == "INR"
    assert any("sample" in w for w in est.warnings)
    assert "not a quotation" in est.label


def test_estimate_rejects_unit_mismatch() -> None:
    bad = load_rates("sample-inr-v0").model_copy(deep=True)
    bad.rates[0].unit = "m2"  # masonry is in m3
    with pytest.raises(ValueError, match="unit mismatch"):
        estimate(compute(tiny()), RateTable.model_validate(bad.model_dump()))


def test_rate_table_rejects_path_tricks() -> None:
    with pytest.raises(ValueError):
        load_rates("../x")


def test_plan_svg_is_valid_and_labels_every_room() -> None:
    opt = generate(BRIEFS[0])[0]
    for level, floor in enumerate(opt.floors):
        svg = plan_svg(opt, level)
        ET.fromstring(svg)  # well-formed XML
        for r in floor.rooms:
            assert r.name in svg
        assert "NOT FOR CONSTRUCTION" in svg
    assert len(schedule(opt)) == sum(len(f.rooms) for f in opt.floors)


def _bbox(settings: ifcopenshell.geom.settings, product: ifcopenshell.entity_instance) -> np.ndarray:
    shape = ifcopenshell.geom.create_shape(settings, product)
    v = np.array(shape.geometry.verts).reshape(-1, 3)
    return np.array([v.min(axis=0), v.max(axis=0)])


def test_ifc_reads_back_matching_the_layout(tmp_path: Path) -> None:
    opt = generate(BRIEFS[0])[0]
    path = tmp_path / "house.ifc"
    build(opt).write(str(path))
    f = ifcopenshell.open(str(path))
    rooms = {r.name: r for fl in opt.floors for r in fl.rooms}
    spaces = f.by_type("IfcSpace")
    assert sorted(s.Name for s in spaces) == sorted(rooms)
    assert len(f.by_type("IfcWall")) == sum(len(walls(fl)) for fl in opt.floors)
    assert len(f.by_type("IfcBuildingStorey")) == len(opt.floors)
    settings = ifcopenshell.geom.settings()
    settings.set("use-world-coords", True)
    for s in spaces:
        r = rooms[s.Name]
        lo, hi = _bbox(settings, s)
        row = next(x for x in schedule(opt) if x.room_id == r.id)
        assert lo[0] > r.rect.x and lo[1] > r.rect.y  # starts at the wall face, not its centreline
        assert hi[0] - lo[0] == pytest.approx(row.width_m, abs=2e-3)
        assert hi[1] - lo[1] == pytest.approx(row.depth_m, abs=2e-3)


def test_ifc_global_ids_are_deterministic() -> None:
    opt = generate(BRIEFS[3])[0]
    ids_a = sorted(e.GlobalId for e in build(opt).by_type("IfcRoot"))
    ids_b = sorted(e.GlobalId for e in build(opt).by_type("IfcRoot"))
    assert ids_a == ids_b
    assert len(set(ids_a)) == len(ids_a)


def test_doors_and_windows_cut_voids_in_their_walls() -> None:
    opt = generate(BRIEFS[0])[0]
    f = build(opt)
    fills = f.by_type("IfcDoor") + f.by_type("IfcWindow")
    assert fills and all(e.FillsVoids for e in fills)
    for void in f.by_type("IfcOpeningElement"):
        assert void.VoidsElements and void.VoidsElements[0].RelatingBuildingElement.is_a("IfcWall")
    settings = ifcopenshell.geom.settings()
    wall = fills[0].FillsVoids[0].RelatingOpeningElement.VoidsElements[0].RelatingBuildingElement
    assert ifcopenshell.geom.create_shape(settings, wall)  # wall geometry with the cut still builds


def test_schedule_and_plan_show_clear_inside_sizes() -> None:
    """ARCH-165: sizes were measured to wall centrelines."""
    living = next(r for r in schedule(tiny()) if r.name == "Living")
    assert living.width_m == pytest.approx(3.8275, abs=1e-3)  # 4 - 0.115 (outer) - 0.0575 (inner)
    assert living.depth_m == pytest.approx(3.77, abs=1e-3)  # outer wall on both sides
    assert living.area_m2 == pytest.approx(3.8275 * 3.77, abs=0.01)
    assert "14.4 m² (3.83 × 3.77 m)" in plan_svg(tiny(), 0)


@pytest.mark.parametrize("b", [BRIEFS[0], BRIEFS[3], BRIEFS[8]])
def test_stairs_are_open_to_the_corridor(b: DesignBrief) -> None:
    """ARCH-167: a solid wall closed the stairs off from the corridor."""
    opts = generate(b, n=3)
    assert opts
    for o in opts:
        for f in o.floors:
            assert f.stair and f.corridor
            mid = f.stair.x + f.stair.w / 2
            blocking = [w for w in walls(f) if w.y1 == w.y2 == round(f.stair.y, 2) and w.x1 < mid < w.x2]
            assert not blocking
            assert stair_is_open(f)
        checks = run_checks(o, b, load_pack(b.rule_pack))
        results = [c.result for c in checks if c.rule_id == "stair.reachable"]
        assert results == ["pass"] * len(o.floors)
    cut_off = opts[0].model_copy(deep=True)
    stair = cut_off.floors[0].stair
    assert stair
    cut_off.floors[0].stair = stair.model_copy(update={"y": stair.y + 0.5, "d": stair.d - 0.5})
    checks = run_checks(cut_off, b, load_pack(b.rule_pack))
    assert [c.result for c in checks if c.rule_id == "stair.reachable"] == ["fail", "pass"]


def test_plan_labels_the_outside_size() -> None:
    """ARCH-168: the overall size was measured between wall centrelines."""
    svg = plan_svg(tiny(), 0)  # 6 x 4 m between centrelines
    assert ">6.23 m outside<" in svg and ">4.23 m<" in svg and ">outside<" in svg


@pytest.mark.parametrize("b", [BRIEFS[0], BRIEFS[3], BRIEFS[8]])
def test_no_unused_gap_behind_the_stairs(b: DesignBrief) -> None:
    """ARCH-169: the stairs stopped at 3.0 m, which left a closed-off gap behind them."""
    opts = generate(b, n=3)
    assert opts
    for f in (f for o in opts for f in o.floors):
        assert f.stair
        assert f.stair.y + f.stair.d == pytest.approx(f.footprint.y + f.footprint.d, abs=1e-6)


@pytest.mark.parametrize("width", [6.0, 9.0, 20.0])
def test_plan_title_fits_the_sheet(width: float) -> None:
    """ARCH-175: on narrow plots the title text ran past its box and was cut off."""
    opt = tiny().model_copy(
        update={"plot": Rect(x=0, y=0, w=width, d=9), "rule_pack": "bengaluru-residential-v0"}
    )
    root = ET.fromstring(plan_svg(opt, 0, project="A very long project name " * 8))
    ns = "{http://www.w3.org/2000/svg}"
    sheet = float(root.attrib["width"])
    texts = [t for t in root.iter(f"{ns}text") if t.attrib["x"] == "20"]
    assert len(texts) == 3
    for t in texts:  # 0.6 em per character, as the room labels use
        assert 20 + 0.6 * float(t.attrib["font-size"]) * len(t.text or "") <= sheet - 10, t.text
    words = " ".join(t.text or "" for t in texts)
    assert "bengaluru-residential-v0" in words and "generator" in words and "blue: windows" in words
    plot = next(r for r in root.iter(f"{ns}rect") if r.attrib.get("stroke") == "#999")
    left, wide = float(plot.attrib["x"]), float(plot.attrib["width"])
    assert left == pytest.approx(sheet - left - wide, abs=1)  # the plot stays in the middle
