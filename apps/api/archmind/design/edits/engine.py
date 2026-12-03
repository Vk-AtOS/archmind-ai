"""preview() and compare(): pure functions, no database (ARCH-200)."""

from typing import Literal

from pydantic import BaseModel

from archmind.design.brief import DesignBrief
from archmind.design.edits.brief_edit import changed_brief
from archmind.design.edits.diff import OptionDiff, analyse, diff_analyses
from archmind.design.edits.invariants import validate_edit
from archmind.design.edits.ops import ChangeBrief, EditOp, EditRefused, MoveWall, ResizeRoom, Side, mm_to_m
from archmind.design.edits.shift import Report, edge_of, move_run, span_of
from archmind.design.estimate import RateTable
from archmind.design.layout import Floor, LayoutOption, Room, _score, generate
from archmind.design.rules import RulePack
from archmind.design.setbacks import explain_no_layout


class OptionState(BaseModel):
    """An option as the engine needs it: its layout and the brief it was generated for."""

    layout: LayoutOption
    brief: DesignBrief


class Alternative(BaseModel):
    layout: LayoutOption
    diff: OptionDiff  # against the option the preview was made from


class EditPreview(BaseModel):
    op: EditOp
    kind: Literal["revision", "regeneration"]
    layout: LayoutOption | None = None  # revision: the edited layout (not saved)
    diff: OptionDiff | None = None  # revision: against the option it came from
    notes: list[str] = []  # what moved, in plain words
    brief: DesignBrief | None = None  # regeneration: the changed brief (not saved)
    alternatives: list[Alternative] = []  # regeneration: the new options (not saved)


def _room(opt: LayoutOption, room_id: str) -> tuple[Floor, Room]:
    for f in opt.floors:
        for r in f.rooms:
            if r.id == room_id:
                return f, r
    raise EditRefused("unknown_room", f"There is no room {room_id!r} in this option.")


def _floor(opt: LayoutOption, level: int | None) -> Floor:
    f = next((f for f in opt.floors if f.level == level), None)
    if f is None:
        raise EditRefused("unknown_floor", f"This option has no floor {level}.")
    return f


def move_wall(opt: LayoutOption, op: MoveWall) -> tuple[LayoutOption, Report]:
    """The layout after moving one wall. Raises EditRefused; `opt` is not changed."""
    dist = mm_to_m(op.distance_mm)
    if dist == 0:
        raise EditRefused("no_change", "A move of 0 mm changes nothing.")
    if op.room_id is not None:
        floor, room = _room(opt, op.room_id)
        rect = room.rect
    else:
        floor = _floor(opt, op.floor)
        rect = floor.footprint
    axis, coord, sign = edge_of(rect, op.side)
    new, report = move_run(opt, floor.level, axis, coord, span_of(rect, axis), sign * dist)
    validate_edit(new, report)
    return _finish(new), report


def _finish(opt: LayoutOption) -> LayoutOption:
    """Re-run the layout validators (closed sides, terraces) and re-score."""
    out = LayoutOption.model_validate(opt.model_dump(mode="json"))
    out.score = _score(out)
    return out


def resize(opt: LayoutOption, op: ResizeRoom) -> tuple[LayoutOption, Report]:
    floor, room = _room(opt, op.room_id)
    size = mm_to_m(op.size_mm)
    rect = floor.clear(room.rect) if op.measure == "clear" else room.rect
    now = rect.w if op.dimension == "width" else rect.d
    delta_mm = round((size - now) * 1000, 1)  # float noise out of the 0.1 mm grid
    if delta_mm == 0:
        raise EditRefused("no_change", f"{room.name} is already {op.size_mm:g} mm {op.dimension}.")
    sides: list[Side] = (
        [op.move_side]
        if op.move_side
        else (["right", "left"] if op.dimension == "width" else ["rear", "front"])
    )
    first: EditRefused | None = None
    for side in sides:
        try:
            return move_wall(opt, MoveWall(room_id=room.id, side=side, distance_mm=delta_mm))
        except EditRefused as e:
            if first is None:
                first = e
            elif e.message != first.message:
                first = EditRefused(
                    first.code, f"{first.message} The {side} wall could not move either: {e.message}"
                )
    assert first is not None
    raise first


def preview(
    option: LayoutOption, brief: DesignBrief, pack: RulePack, op: EditOp, rates: RateTable
) -> EditPreview:
    """Work out an edit without saving anything. Raises EditRefused if it breaks a geometric invariant.
    An edit that makes a rule check fail is not refused: the failing check is in `diff.checks`."""
    before = analyse(option, brief, pack, rates)
    if isinstance(op, ChangeBrief):
        new_brief = changed_brief(brief, op)
        layouts = generate(new_brief, n=3)
        if not layouts:
            raise EditRefused("no_layout", explain_no_layout(new_brief))
        alts = [
            Alternative(
                layout=lo, diff=diff_analyses(option, before, lo, analyse(lo, new_brief, pack, rates))
            )
            for lo in layouts
        ]
        return EditPreview(op=op, kind="regeneration", brief=new_brief, alternatives=alts)
    new, report = move_wall(option, op) if isinstance(op, MoveWall) else resize(option, op)
    after = analyse(new, brief, pack, rates)
    return EditPreview(
        op=op,
        kind="revision",
        layout=new,
        diff=diff_analyses(option, before, new, after),
        notes=report.notes(),
    )


def compare(a: OptionState, b: OptionState, pack: RulePack, rates: RateTable) -> OptionDiff:
    """The difference from option a to option b: two options of one project (one pack, one rate table)."""
    return diff_analyses(
        a.layout, analyse(a.layout, a.brief, pack, rates), b.layout, analyse(b.layout, b.brief, pack, rates)
    )
