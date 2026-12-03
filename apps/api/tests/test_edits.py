"""Edit engine (ARCH-200): operations, refusals, invariants, exactness and the diff. No database."""

import json
import random
from functools import cache

import pytest

from archmind.design.brief import DesignBrief
from archmind.design.checks import hard_failures, run_checks
from archmind.design.edits import (
    ChangeBrief,
    EditRefused,
    MoveWall,
    OptionState,
    ResizeRoom,
    compare,
    preview,
)
from archmind.design.edits.engine import move_wall
from archmind.design.edits.invariants import invariant_violations
from archmind.design.edits.ops import CODES, EditOp, mm_to_m
from archmind.design.estimate import RateTable, load_rates
from archmind.design.geometry import Rect
from archmind.design.layout import Floor, LayoutOption, Room, generate
from archmind.design.rules import RulePack, load_pack
from tests.test_api import BRIEF

PACK = load_pack("generic-metric-v0")
RATES = load_rates("sample-inr-v1")


@cache
def two_floor() -> tuple[DesignBrief, LayoutOption]:
    brief = DesignBrief.model_validate({**BRIEF, "rule_pack": "generic-metric-v0"})
    return brief, generate(brief, n=1)[0]


def hand() -> tuple[DesignBrief, LayoutOption]:
    """Two rooms side by side on one floor, small enough to compute by hand (see the tests that use it)."""
    brief = DesignBrief.model_validate(
        {
            "plot_width_m": 12,
            "plot_depth_m": 12,
            "setbacks": {"front": 3, "rear": 1.5, "left": 2, "right": 2},
            "floors": 1,
            "rooms": [{"type": "living"}, {"type": "kitchen"}, {"type": "bathroom"}],
        }
    )
    rooms = [
        Room(
            id="F0-Living",
            type="living",
            name="Living",
            floor=0,
            rect=Rect(x=2, y=3, w=3.5, d=5),
            target_area_m2=16,
        ),
        Room(
            id="F0-Kitchen",
            type="kitchen",
            name="Kitchen",
            floor=0,
            rect=Rect(x=5.5, y=3, w=1.7, d=5),
            target_area_m2=8,
        ),
    ]
    floor = Floor(level=0, footprint=Rect(x=2, y=3, w=5.2, d=5), corridor=None, stair=None, rooms=rooms)
    layout = LayoutOption(
        id="hand", seed=0, rule_pack="generic-metric-v0", plot=Rect(x=0, y=0, w=12, d=12), floors=[floor]
    )
    return brief, layout


def run(
    op: EditOp,
    which: tuple[DesignBrief, LayoutOption] | None = None,
    pack: RulePack = PACK,
    rates: RateTable = RATES,
):
    brief, layout = which or two_floor()
    return preview(layout, brief, pack, op, rates)


def refused(op: EditOp, which: tuple[DesignBrief, LayoutOption] | None = None) -> EditRefused:
    with pytest.raises(EditRefused) as e:
        run(op, which)
    assert e.value.code in CODES and e.value.message
    return e.value


def room(layout: LayoutOption, rid: str) -> Rect:
    return next(r.rect for f in layout.floors for r in f.rooms if r.id == rid)


def test_move_internal_wall_changes_both_neighbours_by_the_same_amount() -> None:
    brief, layout = hand()
    pv = run(MoveWall(room_id="F0-Living", side="right", distance_mm=-400), (brief, layout))
    assert pv.layout is not None and pv.diff is not None and pv.kind == "revision"
    assert room(pv.layout, "F0-Living").w == pytest.approx(3.1, abs=1e-9)
    assert room(pv.layout, "F0-Kitchen").x == pytest.approx(5.1, abs=1e-9)
    assert room(pv.layout, "F0-Kitchen").w == pytest.approx(2.1, abs=1e-9)
    assert pv.layout.floors[0].footprint == layout.floors[0].footprint  # an internal wall: footprint stays
    by_id = {c.room_id: c for c in pv.diff.rooms}
    assert (
        by_id["F0-Living"].before.clear_width_m == 3.3275 and by_id["F0-Living"].after.clear_width_m == 2.9275
    )  # type: ignore[union-attr]
    assert by_id["F0-Kitchen"].after.clear_width_m == 1.9275  # type: ignore[union-attr]
    assert pv.diff.footprints == []


def test_checks_diff_hand_case() -> None:
    """Living clear width 3.3275 -> 2.9275 m against a 3.0 m minimum (generic pack): newly failing.
    Kitchen clear width 1.5275 -> 1.9275 m against 1.8 m: newly resolved. Areas stay above their minimums."""
    pv = run(MoveWall(room_id="F0-Living", side="right", distance_mm=-400), hand())
    assert pv.diff is not None
    c = pv.diff.checks
    assert [(x.rule_id, x.subject) for x in c.newly_failing] == [("room.living.width.min", "F0-Living")]
    assert [(x.rule_id, x.subject) for x in c.newly_resolved] == [
        ("room.kitchen_dining.width.min", "F0-Kitchen")
    ]
    assert (c.newly_failing[0].measured_before, c.newly_failing[0].measured_after) == (3.327, 2.927)
    assert c.fails_after == c.fails_before  # one more and one less
    assert c.unchanged_count + len(c.other_changes) + 2 == len(run_checks_count(hand()))
    # wording comes from summary.py: a provisional pack never reads as an approval
    assert "provisional" not in c.summary_after.text or c.summary_after.tone != "verified"
    assert c.summary_after.tone == "fail"


def run_checks_count(which: tuple[DesignBrief, LayoutOption]) -> list[object]:
    brief, layout = which
    return list(run_checks(layout, brief, PACK))


def test_quantity_and_estimate_diff_hand_case() -> None:
    """Kitchen's external wall 500 mm out on a 5.2 x 5 m footprint (outer face 5.43 x 5.23 m).
    built-up +0.5 x 5.23 = 2.615; external wall +1.0 m (2 x 0.5) so +3.0 m2 of wall;
    masonry 3.0 x 0.23 = 0.69; plaster 2 x 3.0 = 6.0; kitchen carpet +0.5 x 4.77 (clear depth) = 2.385."""
    pv = run(MoveWall(room_id="F0-Kitchen", side="right", distance_mm=500), hand())
    assert pv.diff is not None
    q = {x.item_id: x.delta for x in pv.diff.quantities}
    assert q["built_up_area"] == 2.615 and q["slab_area"] == 2.615
    assert q["ext_wall_length"] == 1.0 and q["ext_wall_area"] == 3.0
    assert q["masonry_volume"] == 0.69 and q["plaster_area"] == 6.0
    assert q["carpet_area"] == 2.385 and q["flooring_area"] == 2.385
    assert "int_wall_length" not in q  # the partition did not change
    lines = {x.item_id: x for x in pv.diff.estimate.lines}
    for item, d in (("masonry_volume", 0.69), ("plaster_area", 6.0), ("flooring_area", 2.385)):
        rate = next(r.rate for r in RATES.rates if r.item_id == item)
        assert lines[item].amount_delta == pytest.approx(round(rate * d, 2), abs=0.011)
    assert pv.diff.estimate.total_delta == pytest.approx(
        sum(x.amount_delta for x in lines.values()), abs=0.05
    )
    assert pv.diff.estimate.total_after - pv.diff.estimate.total_before == pytest.approx(
        pv.diff.estimate.total_delta, abs=0.011
    )
    assert pv.diff.footprints[0].after == Rect(x=2, y=3, w=5.7, d=5)


@pytest.mark.parametrize("mm", [1, -1, 0.1, -0.1, 2, 37.3])
def test_small_moves_are_exact(mm: float) -> None:
    brief, layout = hand()
    pv = run(MoveWall(room_id="F0-Living", side="right", distance_mm=mm), (brief, layout))
    assert pv.layout is not None and pv.diff is not None
    want = mm / 1000
    assert room(pv.layout, "F0-Living").w == pytest.approx(3.5 + want, abs=1e-12)
    assert room(pv.layout, "F0-Kitchen").w == pytest.approx(1.7 - want, abs=1e-12)
    living = next(c for c in pv.diff.rooms if c.room_id == "F0-Living")
    assert living.after.clear_width_m - living.before.clear_width_m == pytest.approx(want, abs=1e-9)  # type: ignore[union-attr]
    # and it survives a JSON save and load exactly (the database column is JSON)
    again = LayoutOption.model_validate(json.loads(json.dumps(pv.layout.model_dump(mode="json"))))
    assert again.floors == pv.layout.floors


def test_one_millimetre_shows_in_the_derived_drawing_data() -> None:
    """Walls were rounded to 1 cm before ARCH-200, which would hide this."""
    from archmind.design.walls import walls

    brief, layout = hand()
    pv = run(MoveWall(room_id="F0-Living", side="right", distance_mm=1), (brief, layout))
    assert pv.layout is not None
    xs = {round(w.x1, 4) for w in walls(pv.layout.floors[0]) if w.x1 == w.x2}
    assert 5.501 in xs and 5.5 not in xs


def test_the_original_is_not_changed() -> None:
    brief, layout = two_floor()
    before = layout.model_dump_json()
    run(MoveWall(room_id="F0-Living", side="left", distance_mm=300))
    run(ResizeRoom(room_id="F0-Living", dimension="width", size_mm=3500))
    assert layout.model_dump_json() == before


def test_the_stair_moves_with_its_wall_on_every_floor() -> None:
    brief, layout = two_floor()
    f0, f1 = layout.floors
    assert f0.stair and f1.stair and f0.stair == f1.stair
    at_left = f0.stair.x < f0.footprint.x + 0.01
    # the partition between the stair and the room beside it: both change, on both floors
    beside = next(r for r in f0.rooms if r.rect.touches(f0.stair))
    pv = run(MoveWall(room_id=beside.id, side="left" if at_left else "right", distance_mm=-250))
    assert pv.layout is not None
    n0, n1 = pv.layout.floors
    assert n0.stair == n1.stair and n0.stair != f0.stair
    assert n0.footprint == f0.footprint and n1.footprint == f1.footprint
    assert len(pv.notes) == 2 and invariant_violations(pv.layout) == []
    # the stair's external wall: the footprint of both floors moves, and so does the stair
    ext = run(MoveWall(floor=0, side="left" if at_left else "right", distance_mm=200))
    assert ext.layout is not None
    e0, e1 = ext.layout.floors
    assert e0.stair == e1.stair and e0.footprint != f0.footprint and e1.footprint != f1.footprint
    assert invariant_violations(ext.layout) == []


def test_lower_wall_out_makes_a_terrace_and_upper_wall_out_drags_the_lower_one() -> None:
    brief, layout = two_floor()
    f0, f1 = layout.floors
    # a side where both floors are flush and the stair is not involved: the side away from the stair
    far = "right" if f0.stair.x < f0.footprint.x + 0.01 else "left"  # type: ignore[union-attr]
    ground = next(
        r
        for r in f0.rooms
        if (r.rect.x + r.rect.w if far == "right" else r.rect.x)
        == (f0.footprint.x + f0.footprint.w if far == "right" else f0.footprint.x)
    )
    upper = next(
        r
        for r in f1.rooms
        if (r.rect.x + r.rect.w if far == "right" else r.rect.x)
        == (f1.footprint.x + f1.footprint.w if far == "right" else f1.footprint.x)
    )
    out = run(MoveWall(room_id=ground.id, side=far, distance_mm=100))  # type: ignore[arg-type]
    assert out.layout is not None
    assert out.layout.floors[0].footprint != f0.footprint and out.layout.floors[1].footprint == f1.footprint
    up = run(MoveWall(room_id=upper.id, side=far, distance_mm=100))  # type: ignore[arg-type]
    assert up.layout is not None
    assert up.layout.floors[0].footprint != f0.footprint and up.layout.floors[1].footprint != f1.footprint
    inward = run(MoveWall(room_id=ground.id, side=far, distance_mm=-100))  # type: ignore[arg-type]
    assert inward.layout is not None
    assert inward.layout.floors[1].footprint != f1.footprint  # the upper wall comes in with it


def test_boundary_wall_by_floor() -> None:
    brief, layout = hand()
    pv = run(MoveWall(floor=0, side="rear", distance_mm=200), (brief, layout))
    assert pv.layout is not None
    assert pv.layout.floors[0].footprint == Rect(x=2, y=3, w=5.2, d=5.2)
    assert all(r.rect.d == 5.2 for r in pv.layout.floors[0].rooms)


def test_resize_room_by_clear_and_centreline() -> None:
    brief, layout = hand()
    pv = run(ResizeRoom(room_id="F0-Living", dimension="width", size_mm=3000), (brief, layout))
    assert pv.diff is not None
    living = next(c for c in pv.diff.rooms if c.room_id == "F0-Living")
    assert living.after.clear_width_m == 3.0  # type: ignore[union-attr]
    pv = run(
        ResizeRoom(room_id="F0-Living", dimension="depth", size_mm=5200, measure="centreline"),
        (brief, layout),
    )
    assert pv.layout is not None and room(pv.layout, "F0-Living").d == 5.2
    assert (
        refused(ResizeRoom(room_id="F0-Living", dimension="width", size_mm=3327.5), (brief, layout)).code
        == "no_change"
    )


def test_resize_falls_back_to_the_other_wall() -> None:
    brief, layout = hand()
    # Kitchen's right wall is external and moves out; the left one is shared with the living room.
    pv = run(ResizeRoom(room_id="F0-Kitchen", dimension="width", size_mm=2500), (brief, layout))
    assert pv.layout is not None and room(pv.layout, "F0-Kitchen").x == 5.5
    # Living at 3.0 m clear wide by moving its right wall would need the kitchen to give way; asking for a
    # width the kitchen cannot give makes the engine use the left (external) wall instead.
    pv = run(ResizeRoom(room_id="F0-Living", dimension="width", size_mm=4500), (brief, layout))
    assert pv.layout is not None
    assert room(pv.layout, "F0-Living").x < 2 and room(pv.layout, "F0-Kitchen").w == 1.7
    both = refused(ResizeRoom(room_id="F0-Living", dimension="width", size_mm=40_000), (brief, layout))
    assert both.code in ("outside_plot", "room_too_small", "bad_distance")


def test_refusals_have_codes_and_name_the_limit() -> None:
    brief, layout = hand()
    h = (brief, layout)
    assert refused(MoveWall(room_id="nope", side="left", distance_mm=5), h).code == "unknown_room"
    assert refused(MoveWall(floor=4, side="left", distance_mm=5), h).code == "unknown_floor"
    assert refused(MoveWall(room_id="F0-Living", side="left", distance_mm=0), h).code == "no_change"
    for bad in (0.05, 1e9, float("inf")):
        assert refused(MoveWall(room_id="F0-Living", side="left", distance_mm=bad), h).code == "bad_distance"
    small = refused(MoveWall(room_id="F0-Kitchen", side="left", distance_mm=-900), h)
    assert small.code == "room_too_small" and "900 mm" in small.message and "Kitchen" in small.message
    gone = refused(MoveWall(room_id="F0-Living", side="right", distance_mm=-4000), h)
    assert gone.code == "room_too_small"
    out = refused(MoveWall(room_id="F0-Kitchen", side="right", distance_mm=5000), h)
    assert out.code == "outside_plot" and "mm beyond the plot boundary" in out.message


def test_a_step_is_refused() -> None:
    """Living's rear wall is shared with a room on only part of its length."""
    brief, layout = hand()
    f = layout.floors[0]
    f.rooms.append(
        Room(
            id="F0-Hall",
            type="bathroom",
            name="Hall",
            floor=0,
            rect=Rect(x=2, y=8, w=2, d=2),
            target_area_m2=4,
        )
    )
    f.footprint = Rect(x=2, y=3, w=5.2, d=7)
    f.rooms[1].rect = Rect(x=5.5, y=3, w=1.7, d=7)
    f.rooms.append(
        Room(
            id="F0-Hall2",
            type="bathroom",
            name="Hall2",
            floor=0,
            rect=Rect(x=4, y=8, w=1.5, d=2),
            target_area_m2=4,
        )
    )
    f.rooms[0].rect = Rect(x=2, y=3, w=3.5, d=5)
    # the wall at y=8 below Living spans x 2..5.5, as do the rooms below it (2..4 and 4..5.5): it moves
    assert (
        run(MoveWall(room_id="F0-Living", side="rear", distance_mm=100), (brief, layout)).layout is not None
    )
    # make the far side stop short: Hall2 narrower leaves a gap, which is not a tiling any more
    f.rooms[-1].rect = Rect(x=4, y=8, w=1.0, d=2)
    assert (
        refused(MoveWall(room_id="F0-Living", side="rear", distance_mm=100), (brief, layout)).code
        == "wall_not_straight"
    )


def test_broken_layouts_are_reported_by_the_safety_net() -> None:
    brief, layout = hand()
    layout.floors[0].rooms[1].rect = Rect(x=5.4, y=3, w=1.8, d=5)  # overlaps by 100 mm
    assert "overlap" in [v.code for v in invariant_violations(layout)]
    layout.floors[0].rooms[1].rect = Rect(x=5.6, y=3, w=1.6, d=5)  # 100 mm gap
    assert [v.code for v in invariant_violations(layout)] == ["gap"]


def test_stair_mismatch_is_refused() -> None:
    brief, layout = two_floor()
    bad = layout.model_copy(deep=True)
    assert bad.floors[1].stair is not None
    s = bad.floors[1].stair
    bad.floors[1].stair = Rect(x=s.x + 0.1, y=s.y, w=s.w, d=s.d)
    assert (
        refused(MoveWall(room_id="F0-Living", side="front", distance_mm=1), (brief, bad)).code
        == "stair_mismatch"
    )


def terraced() -> tuple[DesignBrief, LayoutOption]:
    """Ground 6 m wide, upper floor only 4 m wide on the same left edge: 2 m of terrace on the right."""
    brief, one = hand()

    def r(rid: str, x: float, w: float, level: int) -> Room:
        return Room(
            id=rid, type="bedroom", name=rid, floor=level, rect=Rect(x=x, y=3, w=w, d=5), target_area_m2=12
        )

    ground = Floor(
        level=0,
        footprint=Rect(x=2, y=3, w=6, d=5),
        corridor=None,
        stair=None,
        rooms=[r("F0-A", 2, 2, 0), r("F0-B", 4, 4, 0)],
    )
    upper = Floor(
        level=1,
        footprint=Rect(x=2, y=3, w=4, d=5),
        corridor=None,
        stair=None,
        rooms=[r("F1-C", 2, 2, 1), r("F1-D", 4, 2, 1)],
    )
    one.floors = [ground, upper]
    return brief, LayoutOption.model_validate(one.model_dump(mode="json"))


def test_upper_floor_may_not_overhang_the_one_below() -> None:
    brief, layout = terraced()
    assert layout.floors[1].terrace == Rect(x=6, y=3, w=2, d=5)
    ok = run(MoveWall(room_id="F0-B", side="right", distance_mm=-1500), (brief, layout))
    assert ok.layout is not None and ok.layout.floors[1].terrace == Rect(x=6, y=3, w=0.5, d=5)
    over = refused(MoveWall(room_id="F0-B", side="right", distance_mm=-2200), (brief, layout))
    assert over.code == "upper_overhangs" and "Floor 1" in over.message
    # moving the upper wall out until it is flush with the ground floor wall is fine; one more mm is not
    flush = run(MoveWall(room_id="F1-D", side="right", distance_mm=2000), (brief, layout))
    assert flush.layout is not None and flush.layout.floors[1].terrace is None
    assert (
        refused(MoveWall(room_id="F1-D", side="right", distance_mm=2001), (brief, layout)).code
        == "upper_overhangs"
    )


def test_rule_failures_do_not_refuse_an_edit() -> None:
    """Shrinking the living room under its minimum is applied; the failing check is in the diff."""
    brief, layout = hand()
    pv = run(MoveWall(room_id="F0-Living", side="right", distance_mm=-400), (brief, layout))
    assert pv.layout is not None and pv.diff is not None
    assert pv.diff.checks.newly_failing
    assert any(c.result == "fail" for c in run_checks(pv.layout, brief, PACK))


def test_invariants_hold_after_random_valid_moves() -> None:
    """Property loop, fixed seed: 300 random moves on a two-floor layout, chained; accepted moves keep
    the rooms tiling the footprint, refused moves carry a code, and the stair stays equal on every floor."""
    rng = random.Random(20_000)
    brief, layout = two_floor()
    ids = [(r.id) for f in layout.floors for r in f.rooms]
    accepted = refused_n = 0
    cur = layout
    for _ in range(300):
        op = MoveWall(
            room_id=rng.choice(ids),
            side=rng.choice(["front", "rear", "left", "right"]),
            distance_mm=rng.choice([1, -1, 0.1, 5, -20, 150, -150, 600, -600, 2000, -2000]),
        )
        try:
            new, _ = move_wall(cur, op)
        except EditRefused as e:
            assert e.code in CODES
            refused_n += 1
            continue
        assert invariant_violations(new) == [], op
        stairs = [f.stair for f in new.floors if f.stair]
        assert all(s == stairs[0] for s in stairs)
        accepted += 1
        if rng.random() < 0.7:  # mostly chain on, sometimes branch from the unchanged layout
            cur = new
    assert accepted > 60 and refused_n > 20


def test_moves_that_cancel_return_to_the_start() -> None:
    brief, layout = hand()
    a, _ = move_wall(layout, MoveWall(room_id="F0-Living", side="right", distance_mm=123.4))
    b, _ = move_wall(a, MoveWall(room_id="F0-Living", side="right", distance_mm=-123.4))
    assert [f.rooms for f in b.floors] == [f.rooms for f in layout.floors]


def test_compare_two_options_and_swap() -> None:
    brief, layout = two_floor()
    other = generate(brief, n=2)
    a, b = OptionState(layout=other[0], brief=brief), OptionState(layout=other[-1], brief=brief)
    ab, ba = compare(a, b, PACK, RATES), compare(b, a, PACK, RATES)
    assert ab.estimate.total_delta == pytest.approx(-ba.estimate.total_delta, abs=0.011)
    assert len(ab.checks.newly_failing) == len(ba.checks.newly_resolved)
    same = compare(a, a, PACK, RATES)
    assert same.rooms == [] and same.quantities == [] and same.estimate.total_delta == 0
    assert same.checks.newly_failing == [] and same.checks.other_changes == []


def test_change_brief_previews_new_options() -> None:
    brief, layout = two_floor()
    pv = run(ChangeBrief(bedrooms=2, dining=False), (brief, layout))
    assert pv.kind == "regeneration" and pv.brief is not None and pv.alternatives
    assert sum(r.count for r in pv.brief.rooms if r.type == "bedroom") == 2
    assert not any(r.type == "dining" for r in pv.brief.rooms)
    assert brief.floors == 2 and any(r.type == "dining" for r in brief.rooms)  # the old brief is untouched
    for alt in pv.alternatives:
        assert not hard_failures(alt.layout, pv.brief, PACK)
        assert alt.diff.rooms  # rooms added or removed against the option it was made from


def test_change_brief_refusals() -> None:
    brief, layout = two_floor()
    assert refused(ChangeBrief(), (brief, layout)).code == "no_change"
    assert refused(ChangeBrief(floors=2), (brief, layout)).code == "no_change"
    too_big = refused(ChangeBrief(bedrooms=6, plot_width_mm=7000, plot_depth_mm=7000), (brief, layout))
    assert too_big.code == "invalid_brief" and "m2" in too_big.message
    assert refused(ChangeBrief(setbacks_mm={"left": 20_000}), (brief, layout)).code == "invalid_brief"  # type: ignore[arg-type]
    assert refused(ChangeBrief(plot_width_mm=12000.05), (brief, layout)).code == "bad_distance"


def test_mm_to_m_is_exact() -> None:
    assert mm_to_m(1) == 0.001 and mm_to_m(0.1) == 0.0001 and mm_to_m(-2.5) == -0.0025
    assert mm_to_m(3048) == 3.048
