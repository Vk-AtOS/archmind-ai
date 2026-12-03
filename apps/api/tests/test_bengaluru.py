import pytest

from archmind.design.brief import DesignBrief
from archmind.design.checks import run_checks
from archmind.design.drawings import plan_svg
from archmind.design.ifc import build
from archmind.design.layout import LayoutOption, generate
from archmind.design.quantities import compute
from archmind.design.rules import list_packs, load_pack
from archmind.design.walls import openings

PACK = "bengaluru-residential-v0"


@pytest.mark.parametrize(
    ("w", "d", "front", "rear", "side_id", "side"),
    [  # Karnataka Gazette 5 Jan 2026, UDD 235 MNJ 2025(E), Table 8, at each edge
        (6, 10, 0.75, 0, "setback.side.one.min", 0.6),
        (6, 10.01, 0.9, 0.7, "setback.side.one.min", 0.7),
        (10, 15, 0.9, 0.7, "setback.side.one.min", 0.7),
        (10, 15.01, 1.0, 0.8, "setback.side.min", 0.8),
        (12.5, 20, 1.0, 0.8, "setback.side.min", 0.8),
        (12.5, 20.1, 2.412, 1.608, "setback.side.min", 1.0),
    ],
)
def test_table_8(w: float, d: float, front: float, rear: float, side_id: str, side: float) -> None:
    pack = load_pack(PACK).for_plot(w, d)
    got = [pack.value(i, -1) for i in ("setback.front.min", "setback.rear.min", side_id)]
    assert got == pytest.approx([front, rear, side])
    assert pack.for_plot(w, d) == pack  # resolving twice must not shrink a share again


def test_far_stops_at_360_and_nothing_is_verified_yet() -> None:
    pack = load_pack(PACK)
    assert pack.for_plot(18, 20).value("far.max", -1) == 1.75
    assert pack.for_plot(18, 20.01).get("far.max") is None
    assert pack.for_plot(60, 70).get("setback.front.min") is None  # above 4,000 sq m
    assert all(r.status != "verified" for r in pack.rules)


def test_each_plot_size_gets_at_most_one_value_per_rule() -> None:
    for pack in list_packs():
        for area in (50, 60, 100, 150, 200, 250, 300, 360, 1000, 4000, 5000):
            ids = [r.id for r in pack.for_plot(10, area / 10).rules]
            assert len(ids) == len(set(ids)), (pack.id, area)


def house(w: float, d: float, sb: tuple[float, float, float, float], beds: int) -> DesignBrief:
    rooms = [{"type": "living"}, {"type": "kitchen"}]
    rooms += [{"type": "bedroom", "count": beds}, {"type": "bathroom", "count": 2}]  # type: ignore[dict-item]
    setbacks = dict(zip(("front", "rear", "left", "right"), sb, strict=True))
    return DesignBrief.model_validate(
        {
            "plot_width_m": w,
            "plot_depth_m": d,
            "setbacks": setbacks,
            "floors": 2,
            "rooms": rooms,
            "rule_pack": PACK,
        }
    )


def test_a_gap_on_either_one_side_is_enough_on_a_small_plot() -> None:
    for left, right, want in ((0.7, 0, "pass"), (0, 0.7, "pass"), (0.4, 0.4, "fail")):
        b = house(9.144, 12.192, (0.9, 0.7, left, right), 2)
        checks = run_checks(generate(b, n=1)[0], b, load_pack(PACK))
        sides = [c.result for c in checks if c.rule_id.startswith("setback.side")]
        assert sides == [want]


@pytest.mark.parametrize(
    "b",
    [
        house(9.144, 12.192, (0.9, 0.7, 0.7, 0), 2),  # 30 x 40 ft
        house(12.192, 18.288, (1.0, 0.8, 0.8, 0.8), 3),  # 40 x 60 ft
    ],
    ids=["30x40", "40x60"],
)
def test_common_plots_yield_options_with_no_failed_or_unknown_rules(b: DesignBrief) -> None:
    opts = generate(b, n=3)
    assert len(opts) == 3
    for o in opts:
        assert [c for c in run_checks(o, b, load_pack(PACK)) if c.result != "pass"] == []


def test_outer_wall_faces_stay_inside_the_setbacks() -> None:
    """ARCH-163: walls are centred on the footprint line, so their outer face is 115 mm further out."""
    for w, d, sb in ((6.096, 9.144, (0.75, 0, 0.6, 0)), (9.144, 12.192, (0.9, 0.7, 0.7, 0))):
        b = house(w, d, sb, 1)
        for o in generate(b, n=3):
            for f in o.floors:
                fp, half = f.footprint, 0.115
                assert fp.x - half >= sb[2] - 1e-6 and fp.x + fp.w + half <= w - sb[3] + 1e-6
                assert fp.y - half >= sb[0] - 1e-6 and fp.y + fp.d + half <= d - sb[1] + 1e-6


def test_area_checks_and_setback_check_use_the_outer_face() -> None:
    b = house(9.144, 12.192, (0.9, 0.7, 0.7, 0.7), 2)
    opt = generate(b, n=1)[0].model_copy(deep=True)
    fp = opt.floors[0].footprint
    checks = {(c.rule_id, c.subject): c for c in run_checks(opt, b, load_pack(PACK))}
    outer = (fp.w + 0.23) * (fp.d + 0.23)
    plot = 9.144 * 12.192
    assert checks[("coverage.max", "building")].measured == pytest.approx(outer / plot, abs=1e-3)
    assert checks[("far.max", "building")].measured == pytest.approx(2 * outer / plot, abs=1e-3)
    opt.floors[0].footprint = fp.model_copy(update={"x": b.setbacks.left})  # centreline on the setback line
    moved = {(c.rule_id, c.subject): c.result for c in run_checks(opt, b, load_pack(PACK))}
    assert moved[("footprint.inside_setbacks", "floor 0")] == "fail"


def test_no_windows_on_a_wall_without_a_gap() -> None:
    """ARCH-164: windows were put on walls right at the neighbour's boundary."""
    b = house(9.144, 12.192, (0.9, 0.7, 0.7, 0.7), 2)
    data = generate(b, n=1)[0].model_dump()
    fp = data["floors"][0]["footprint"]
    data["plot"]["w"] = fp["x"] + fp["w"] + 0.115  # outer face now exactly on the right boundary
    opt = LayoutOption.model_validate(data)  # as a saved design is loaded
    right = fp["x"] + fp["w"]
    for f in opt.floors:
        windows = [o for o in openings(f) if o.kind == "window"]
        assert windows and not [o for o in windows if not o.horizontal and abs(o.x - right) < 1e-6]


def test_a_room_without_a_window_fails_and_generated_rooms_all_have_one() -> None:
    b = house(9.144, 12.192, (0.9, 0.7, 0.7, 0), 2)
    opts = generate(b, n=3)
    assert opts
    for o in opts:
        windowed = {x.room_id for f in o.floors for x in openings(f) if x.kind == "window"}
        assert {r.id for f in o.floors for r in f.rooms} <= windowed
    boxed = opts[0].model_copy(deep=True)
    for f in boxed.floors:
        f.rooms[0].rect = f.rooms[0].rect.model_copy(
            update={"x": f.footprint.x + 1, "y": f.footprint.y + 1, "w": 1, "d": 1}
        )
    checks = [c for c in run_checks(boxed, b, load_pack(PACK)) if c.rule_id == "room.has_window"]
    assert {c.subject for c in checks if c.result == "fail"} == {f.rooms[0].id for f in boxed.floors}


def test_size_checks_measure_between_wall_faces() -> None:
    """ARCH-165: a corridor drawn at exactly its minimum was 115 mm too narrow once built."""
    b = house(9.144, 12.192, (0.9, 0.7, 0.7, 0), 2)
    opts = generate(b, n=3)
    assert opts
    for o in opts:
        got = {(c.rule_id, c.subject): c for c in run_checks(o, b, load_pack(PACK))}
        for f in o.floors:
            assert f.corridor and f.stair
            corridor = got[("corridor.width.min", f"floor {f.level} corridor")]
            assert corridor.measured == pytest.approx(f.corridor.d - 0.115, abs=1e-3)
            assert corridor.result == "pass"
            stair = got[("stair.width.min", f"floor {f.level} stair flight")]
            assert stair.measured == pytest.approx((f.stair.w - 0.115 - 0.0575) / 2, abs=1e-3)  # per flight
    narrow = opts[0].model_copy(deep=True)
    c = narrow.floors[0].corridor
    assert c
    narrow.floors[0].corridor = c.model_copy(update={"d": 1.0})
    checks = run_checks(narrow, b, load_pack(PACK))
    item = next(x for x in checks if x.subject == "floor 0 corridor")
    assert item.result == "fail"


def test_stair_space_fits_two_flights_that_meet_the_step_rules() -> None:
    """ARCH-171 (BBMP Building Bye-laws 2003, 20.6). A 3.0 m storey needs 16 risers of 19 cm or less:
    two flights of 8, so 7 treads of 25 cm plus a 1.0 m landing, and two 1.0 m flights side by side."""
    for w, d, sb in ((9.144, 12.192, (0.9, 0.7, 0.7, 0)), (12.192, 18.288, (1.0, 0.8, 0.8, 0.8))):
        b = house(w, d, sb, 2)
        opts = generate(b, n=3)
        assert opts
        for o in opts:
            for f in o.floors:
                assert f.stair
                c = f.clear(f.stair)
                assert c.w >= 2.0 - 1e-6 and c.d >= 2.75 - 1e-6
            got = {c.rule_id: c for c in run_checks(o, b, load_pack(PACK)) if c.rule_id.startswith("stair.")}
            assert got["stair.width.min"].limit == 1.0 and got["stair.width.min"].result == "pass"
            assert got["stair.length"].limit == 2.75 and got["stair.length"].result == "pass"
            assert got["stair.flight.risers.max"].measured == 8

    short = opts[0].model_copy(deep=True)
    stair = short.floors[0].stair
    assert stair
    short.floors[0].stair = stair.model_copy(update={"w": 1.2, "d": 2.5})  # the old width, and too short
    fails = {c.rule_id for c in run_checks(short, b, load_pack(PACK)) if c.result == "fail"}
    assert {"stair.width.min", "stair.length"} <= fails


def test_stairs_without_step_rules_are_unknown_not_pass() -> None:
    b = house(9.144, 12.192, (0.9, 0.7, 0.7, 0), 2)
    pack = load_pack(PACK).model_copy(deep=True)
    pack.rules = [r for r in pack.rules if r.id not in ("stair.tread.min", "stair.riser.max")]
    checks = run_checks(generate(b, n=1)[0], b, pack)
    assert {c.result for c in checks if c.rule_id in ("stair.length", "stair.flight.risers.max")} == {
        "unknown"
    }


@pytest.mark.parametrize(
    ("w", "d", "sb", "beds"),
    [
        (6.096, 9.144, (0.75, 0, 0.6, 0), 1),
        (9.144, 12.192, (0.9, 0.7, 0.7, 0), 2),
        (9.144, 12.192, (0.9, 0.7, 0.7, 0), 3),
        (12.192, 18.288, (1.0, 0.8, 0.8, 0.8), 3),
    ],
)
def test_windows_are_big_enough_and_fit_their_walls(
    w: float, d: float, sb: tuple[float, float, float, float], beds: int
) -> None:
    """ARCH-172 (BBMP Building Bye-laws 2003, 20.11(3)): 1/6 of the floor area, 25% more for kitchens,
    and a 0.9 sq m window in bathrooms. Windows were a fixed size. They are 1.2 m high."""
    b = house(w, d, sb, beds)
    opts = generate(b, n=3)
    assert opts
    for o in opts:
        for f in o.floors:
            ops = openings(f)
            for r in f.rooms:
                c = f.clear(r.rect)
                mine = [x for x in ops if x.room_id == r.id and x.kind == "window"]
                total = sum(x.width for x in mine) * 1.2
                if r.type == "bathroom":
                    assert max(x.width for x in mine) * 1.2 >= 0.9 - 1e-6, r.id
                else:
                    assert total >= c.area / 6 * (1.25 if r.type == "kitchen" else 1) - 1e-6, r.id
                for x in mine:  # inside the room's own clear wall, and clear of any door on that wall
                    at, lo, hi = (x.x, c.x, c.x + c.w) if x.horizontal else (x.y, c.y, c.y + c.d)
                    assert lo <= at - x.width / 2 and at + x.width / 2 <= hi, x.id
                    for y in ops:
                        same = y.horizontal == x.horizontal and (
                            abs(y.y - x.y) < 1e-6 if x.horizontal else abs(y.x - x.x) < 1e-6
                        )
                        if y.id != x.id and same:
                            gap = abs(y.x - x.x) if x.horizontal else abs(y.y - x.y)
                            assert gap >= (x.width + y.width) / 2 + 0.1 - 1e-6, (x.id, y.id)
        areas = [c for c in run_checks(o, b, load_pack(PACK)) if c.rule_id.startswith("window.")]
        assert len(areas) == sum(len(f.rooms) for f in o.floors)
        assert {c.result for c in areas} == {"pass"}


def test_window_area_check_fails_when_too_small_and_is_unknown_without_a_rule() -> None:
    b = house(9.144, 12.192, (0.9, 0.7, 0.7, 0), 2)
    opt = generate(b, n=1)[0]
    strict = load_pack(PACK).model_copy(deep=True)
    for r in strict.rules:
        if r.id.startswith("window."):
            r.value *= 5
    got = [c.result for c in run_checks(opt, b, strict) if c.rule_id.startswith("window.")]
    assert "fail" in got
    strict.rules = [r for r in strict.rules if not r.id.startswith("window.")]
    got = [c.result for c in run_checks(opt, b, strict) if c.rule_id.startswith("window.")]
    assert got and set(got) == {"unknown"}


def with_dining(b: DesignBrief) -> DesignBrief:
    data = b.model_dump()
    return DesignBrief.model_validate({**data, "rooms": [*data["rooms"], {"type": "dining"}]})


def test_kitchen_must_be_bigger_when_there_is_no_dining_room() -> None:
    """ARCH-176 (BBMP Building Bye-laws 2003, 20.2)."""
    b = house(9.144, 12.192, (0.9, 0.7, 0.7, 0), 2)
    opts = generate(b, n=3)
    assert opts
    for o in opts:
        checks = [c for c in run_checks(o, b, load_pack(PACK)) if c.subject == "F0-Kitchen"]
        got = {c.rule_id: (c.limit, c.result) for c in checks}
        assert got["room.kitchen_dining.area.min"] == (7.5, "pass")
        assert got["room.kitchen_dining.width.min"] == (2.1, "pass")
        assert "room.kitchen.area.min" not in got

    b = with_dining(house(12.192, 18.288, (1.0, 0.8, 0.8, 0.8), 3))
    opts = generate(b, n=3)
    assert opts
    for o in opts:
        checks = run_checks(o, b, load_pack(PACK))
        got = {c.rule_id: (c.limit, c.result) for c in checks if c.subject == "F0-Kitchen"}
        assert got["room.kitchen.area.min"] == (5.0, "pass")
        assert "room.kitchen_dining.area.min" not in got
        dining = next(c for c in checks if c.rule_id == "room.dining.area.min")
        assert (dining.limit, dining.result) == (8.0, "pass")


def test_room_height_and_where_the_dining_rule_is_sourced() -> None:
    pack = load_pack(PACK)
    b = house(9.144, 12.192, (0.9, 0.7, 0.7, 0), 2)
    height = next(c for c in run_checks(generate(b, n=1)[0], b, pack) if c.rule_id == "room.height.min")
    assert (height.measured, height.limit, height.result) == (2.85, 2.75, "pass")
    small, large = (pack.for_plot(10, d).get("room.dining.area.min") for d in (12, 12.01))
    assert small and large and small.value == large.value == 8.0
    assert (small.status, large.status) == ("provisional", "internal")  # only stated up to 120 sq m


@pytest.mark.parametrize("dining", [False, True], ids=["no-dining", "dining"])
@pytest.mark.parametrize("beds", [1, 2, 3])
def test_every_30x40_home_gets_three_options_that_pass(beds: int, dining: bool) -> None:
    """ARCH-176: homes with a dining room had never been tried, and most got one option."""
    b = house(9.144, 12.192, (0.9, 0.7, 0.7, 0), beds)
    b = with_dining(b) if dining else b
    opts = generate(b, n=3)
    assert len(opts) == 3
    for o in opts:
        assert [c for c in run_checks(o, b, load_pack(PACK)) if c.result != "pass"] == []


def small_upstairs() -> list[LayoutOption]:
    """One bedroom and a dining room: much less to fit upstairs than downstairs."""
    return generate(with_dining(house(9.144, 12.192, (0.9, 0.7, 0.7, 0), 1)), n=3)


@pytest.mark.parametrize("dining", [False, True], ids=["no-dining", "dining"])
@pytest.mark.parametrize("beds", [1, 2, 3])
@pytest.mark.parametrize(
    ("w", "d", "sb"), [(9.144, 12.192, (0.9, 0.7, 0.7, 0)), (12.192, 18.288, (1.0, 0.8, 0.8, 0.8))]
)
def test_no_room_is_more_than_twice_its_target(
    w: float, d: float, sb: tuple[float, float, float, float], beds: int, dining: bool
) -> None:
    """ARCH-177: an upstairs bathroom could be 26.7 sq m, because both floors were the same size."""
    b = house(w, d, sb, beds)
    opts = generate(with_dining(b) if dining else b, n=3)
    assert len(opts) == 3
    for o in opts:
        for f in o.floors:
            for r in f.rooms:
                assert f.clear(r.rect).area <= 2 * r.target_area_m2, (o.id, r.id)


def test_smaller_upper_floor_keeps_the_stairs_and_gets_a_terrace_with_a_door() -> None:
    opts = small_upstairs()
    assert opts
    for o in opts:
        ground, upper = o.floors
        assert ground.terrace is None and upper.terrace is not None
        assert ground.footprint.contains(upper.footprint) and ground.footprint.contains(upper.terrace)
        assert upper.terrace.area == pytest.approx(ground.footprint.area - upper.footprint.area)
        assert ground.stair == upper.stair  # also when the layout is mirrored
        doors = [x for x in openings(upper) if x.id == "F1-Terrace-D"]
        assert len(doors) == 1 and upper.corridor
        assert upper.corridor.y < doors[0].y < upper.corridor.y + upper.corridor.d
        edges = (upper.terrace.x, upper.terrace.x + upper.terrace.w)
        assert min(abs(doors[0].x - e) for e in edges) < 1e-6  # on the wall the terrace touches
        assert "Terrace" in plan_svg(o, 1) and "Terrace" not in plan_svg(o, 0)


def test_the_slab_covers_the_rooms_under_the_terrace() -> None:
    opts = small_upstairs()
    assert opts
    o = opts[0]
    q = compute(o)
    assert q.get("slab_area").qty == pytest.approx(q.get("built_up_area").qty, abs=0.01)
    slab = next(x for x in build(o).by_type("IfcSlab") if x.Name == "Floor slab 1")
    profile = slab.Representation.Representations[0].Items[0].SweptArea
    points = (
        [tuple(c) for c in profile.OuterCurve.Points.CoordList]
        if hasattr(profile.OuterCurve.Points, "CoordList")
        else [tuple(c.Coordinates) for c in profile.OuterCurve.Points]
    )
    assert max(x[0] for x in points) == pytest.approx(o.floors[0].footprint.w, abs=1e-3)
