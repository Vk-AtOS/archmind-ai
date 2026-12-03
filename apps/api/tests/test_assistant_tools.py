"""The assistant's tools (ARCH-201): typed results, numbers from the engine and the thermal model only."""

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import func, select

from archmind.assistant.tools import (
    describe_design,
    display_kelvin,
    edit_from_fields,
    explain_temperature,
    propose_edit,
    what_changed,
)
from archmind.db import session_factory
from archmind.design import thermal
from archmind.design.edits import ChangeBrief, MoveWall, ResizeRoom, preview
from archmind.models import AssistantMessage, DesignOption
from tests.assistant_helpers import context, living_outside, project, rid
from tests.test_api import org_admin


@pytest.fixture()
def oid(client: TestClient) -> str:
    a, _ = org_admin(client)
    return project(a)[1][0]


def count() -> int:
    with session_factory()() as db:
        return db.scalar(select(func.count()).select_from(DesignOption)) or 0


def messages() -> int:
    with session_factory()() as db:
        return db.scalar(select(func.count()).select_from(AssistantMessage)) or 0


def test_one_millimetre_on_an_outside_wall_changes_the_temperature_with_the_models_sign(oid: str) -> None:
    n = count()
    with context(oid) as ctx:
        op = MoveWall(room_id=rid(ctx, "Living"), side=living_outside(ctx), distance_mm=1)  # type: ignore[arg-type]
        p = propose_edit(ctx, op)
        pv = preview(ctx.layout, ctx.brief, ctx.pack, op, ctx.rates)
        assert pv.layout is not None
        delta = thermal.compare(thermal.assess(ctx.layout, ctx.brief), thermal.assess(pv.layout, ctx.brief))
    assert p.ok and p.kind == "revision" and p.temperature is not None
    t = p.temperature
    assert (
        t.annual_mean_k != 0 and t.annual_mean_k == delta.annual_indoor_mean_c
    )  # full precision, not rounded
    assert t.direction == ("warmer" if t.annual_mean_k > 0 else "cooler")
    assert (
        t.display not in ("0", "0 K", "+0.00 K", "-0.00 K")
        and t.display[0] in "+-"
        and "0.00 K" not in t.display
    )
    assert t.caveat.startswith("Indicative estimate") and t.orientation_assumed
    assert p.cost and p.checks and p.rooms and p.summary == f"Move the {op.side} wall of Living out by 1 mm"
    assert t.before_c + t.annual_mean_k == pytest.approx(t.after_c, abs=1e-9)
    assert count() == n  # a proposal saves nothing


def test_the_cost_and_checks_come_from_the_engines_diff(oid: str) -> None:
    with context(oid) as ctx:
        op = ResizeRoom(room_id=rid(ctx, "Kitchen"), dimension="width", size_mm=900)
        p = propose_edit(ctx, op)
        pv = preview(ctx.layout, ctx.brief, ctx.pack, op, ctx.rates)
    assert pv.diff is not None and p.checks and p.cost
    assert p.cost.delta == pv.diff.estimate.total_delta
    assert [c.rule_id for c in p.checks.newly_failing] == [c.rule_id for c in pv.diff.checks.newly_failing]
    assert p.checks.summary_after == pv.diff.checks.summary_after.text
    assert p.checks.newly_failing, "a 0.9 m kitchen should fail a check"


@pytest.mark.parametrize(
    ("mm", "code"),
    [(60000, "bad_distance"), (0, "no_change"), (0.05, "bad_distance")],
)
def test_a_refused_edit_is_a_result_with_its_reason(oid: str, mm: float, code: str) -> None:
    with context(oid) as ctx:
        p = propose_edit(ctx, MoveWall(room_id=rid(ctx, "Living"), side="front", distance_mm=mm))
    assert not p.ok and p.refused is not None and p.refused.code == code and p.refused.message
    assert p.checks is None and p.temperature is None and p.summary


def test_unknown_room_is_refused_not_raised(oid: str) -> None:
    with context(oid) as ctx:
        p = propose_edit(ctx, MoveWall(room_id="F9-Nope", side="front", distance_mm=5))
    assert not p.ok and p.refused is not None and p.refused.code == "unknown_room"


def test_a_change_of_brief_shows_each_new_option(oid: str) -> None:
    n = count()
    with context(oid) as ctx:
        p = propose_edit(ctx, ChangeBrief(bedrooms=2))
    assert p.ok and p.kind == "regeneration" and len(p.alternatives) == 3
    assert all(a.temperature and a.cost and a.checks for a in p.alternatives)
    assert p.temperature == p.alternatives[0].temperature and "stays" in p.notes[0]
    assert count() == n


def test_describe_design(oid: str) -> None:
    with context(oid) as ctx:
        d = describe_design(ctx)
    assert d.floors == 2 and d.bedrooms == 3 and len(d.rooms) == 8
    assert all(r.external_sides for r in d.rooms if r.name == "Dining")
    assert all(set(r.external_sides) <= {"front", "rear", "left", "right"} for r in d.rooms)
    assert d.checks_summary and d.rule_pack_status == "provisional" and d.revision_of is None


def test_explain_temperature_states_its_limits(oid: str) -> None:
    with context(oid) as ctx:
        e = explain_temperature(ctx)
    assert (
        e.label.startswith("Indicative") and e.unverified_figures and e.assumptions and e.orientation_assumed
    )
    assert any(not a.verified for a in e.assumptions) and e.simplifications


def test_what_changed_compares_with_the_parent(oid: str, client: TestClient) -> None:
    with context(oid) as ctx:
        assert what_changed(ctx).has_parent is False
    a, _ = org_admin(client)
    _, ids = project(a)
    with context(ids[0]) as ctx:
        op = {"op": "move_wall", "room_id": rid(ctx, "Kitchen"), "side": "rear", "distance_mm": 3}
    new = a.post(f"/api/v1/options/{ids[0]}/edits", json=op).json()["options"][0]["id"]
    with context(new) as ctx:
        w = what_changed(ctx)
    assert w.has_parent and w.parent_label == "option-1" and w.rooms and w.checks and w.cost and w.temperature


@pytest.mark.parametrize(
    ("d", "shown"),
    [
        (0.0, "0 K (the model sees no change)"),
        (0.5, "+0.50 K"),
        (-0.0123, "-0.01 K"),
        (0.004, "+4 mK"),
        (-3e-5, "-30 µK"),
        (1.2e-5, "+12 µK"),
        (9.99e-4, "+999 µK"),
        (2.5e-8, "+2.50e-08 K"),
        (-1e-12, "-1.00e-12 K"),
    ],
)
def test_the_display_never_rounds_a_difference_to_zero(d: float, shown: str) -> None:
    assert display_kelvin(d) == shown
    if d:
        assert not display_kelvin(d).lstrip("+-").startswith("0 ") and "0.00 K" not in display_kelvin(d)


def test_edit_from_fields_drops_nulls_and_rejects_nonsense() -> None:
    op = edit_from_fields(
        op="move_wall", room_id="F0-Living", side="left", distance_mm=2.0, bedrooms=None, floor=None
    )
    assert isinstance(op, MoveWall)
    for bad in ({"op": "delete"}, {"op": "move_wall", "side": "up", "distance_mm": 1}):
        with pytest.raises(ValueError):
            edit_from_fields(**bad)


def test_tools_write_nothing(oid: str) -> None:
    n, m = count(), messages()
    with context(oid) as ctx:
        describe_design(ctx)
        explain_temperature(ctx)
        propose_edit(ctx, MoveWall(room_id=rid(ctx, "Living"), side=living_outside(ctx), distance_mm=1))  # type: ignore[arg-type]
    assert (count(), messages()) == (n, m)
