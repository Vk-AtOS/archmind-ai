"""Moving walls in a layout (ARCH-200).

Model. A floor is a footprint rectangle completely covered by non-overlapping rectangles: rooms, the
corridor and the stair. Walls are the edges of those rectangles (walls.py), so a wall is not an object
of its own; moving one means changing the rectangles that have an edge on it.

A wall moves as a whole straight run. The run is every edge on the same line that joins the one you
named end to end. Both sides of an internal run must be covered by edges that span exactly the same
stretch (the run has the same extent on each side), because otherwise moving it leaves a step, and a
step cannot be a rectangle. Such a move is refused. A run on the footprint boundary has rooms on one
side only and moves the footprint with them. Every moved edge keeps its rectangle's other three edges.

Across floors: the stair is one rectangle repeated on every floor, so a run that includes the stair is
moved on every floor, through the stair's edge. An external run moves with the same wall of another
floor only where it must: a lower wall moving in drags the wall above in; an upper wall moving out
drags the wall below out. A lower wall moving out, or an upper wall moving in, leaves the other floor
alone and so makes or changes a terrace.
"""

from dataclasses import dataclass, field
from typing import Literal

from archmind.design.edits.ops import EditRefused, Side
from archmind.design.geometry import EPS, GRID_DP, Rect
from archmind.design.layout import Floor, LayoutOption

Axis = Literal["x", "y"]  # x: the wall is a line of constant x
MIN_ROOM_CLEAR = 0.9  # m between wall faces: no room, however small, is drawn narrower
MIN_PASSAGE_CLEAR = 0.6  # m: corridor and stair
STAIR, CORRIDOR = "stair", "corridor"


def _lo(r: Rect, a: Axis) -> float:
    return r.x if a == "x" else r.y


def _hi(r: Rect, a: Axis) -> float:
    return r.x + r.w if a == "x" else r.y + r.d


def span_of(r: Rect, a: Axis) -> tuple[float, float]:
    """Extent along the wall (the other axis)."""
    return (r.y, r.y + r.d) if a == "x" else (r.x, r.x + r.w)


def _with(r: Rect, a: Axis, lo: float, hi: float) -> Rect:
    lo, hi = round(lo, GRID_DP), round(hi, GRID_DP)
    if a == "x":
        return Rect(x=lo, y=r.y, w=round(hi - lo, GRID_DP), d=r.d)
    return Rect(x=r.x, y=lo, w=r.w, d=round(hi - lo, GRID_DP))


def parts(floor: Floor) -> dict[str, Rect]:
    out = {r.id: r.rect for r in floor.rooms}
    if floor.corridor is not None:
        out[CORRIDOR] = floor.corridor
    if floor.stair is not None:
        out[STAIR] = floor.stair
    return out


def _set(floor: Floor, name: str, rect: Rect) -> None:
    if name == CORRIDOR:
        floor.corridor = rect
    elif name == STAIR:
        floor.stair = rect
    else:
        next(r for r in floor.rooms if r.id == name).rect = rect


def label(floor: Floor, name: str) -> str:
    if name == CORRIDOR:
        return f"the corridor on floor {floor.level}"
    if name == STAIR:
        return f"the stair on floor {floor.level}"
    room = next(r for r in floor.rooms if r.id == name)
    return f"{room.name} (floor {floor.level})"


@dataclass
class Run:
    level: int
    axis: Axis
    coord: float
    before: list[str]  # parts whose far edge is on the line
    after: list[str]  # parts whose near edge is on the line
    external: Literal["low", "high"] | None  # the footprint edge it is, if any


@dataclass
class Shift:
    level: int
    axis: Axis
    coord_before: float
    coord_after: float
    moved: list[str]
    external: bool


@dataclass
class Report:
    shifts: list[Shift] = field(default_factory=list)

    def notes(self) -> list[str]:
        out = []
        for s in self.shifts:
            wall = "external wall" if s.external else "wall"
            d_mm = round((s.coord_after - s.coord_before) * 1000, 1)
            line = "x" if s.axis == "x" else "y"
            out.append(
                f"Floor {s.level}: {wall} on {line} = {s.coord_before:.4f} m moved {d_mm:g} mm; "
                f"changed with it: {', '.join(s.moved)}."
            )
        return out


def _merge(spans: list[tuple[float, float]]) -> list[tuple[float, float]]:
    out: list[tuple[float, float]] = []
    for a, b in sorted(spans):
        if out and a <= out[-1][1] + EPS:
            out[-1] = (out[-1][0], max(out[-1][1], b))
        else:
            out.append((a, b))
    return out


def find_run(floor: Floor, axis: Axis, coord: float, seed: tuple[float, float]) -> Run:
    """The straight run through `seed` on the line at `coord`, or EditRefused('wall_not_straight')."""
    edges: list[tuple[str, bool, tuple[float, float]]] = []  # (part, is_before, span)
    for name, r in parts(floor).items():
        if abs(_hi(r, axis) - coord) < EPS:
            edges.append((name, True, span_of(r, axis)))
        if abs(_lo(r, axis) - coord) < EPS:
            edges.append((name, False, span_of(r, axis)))
    lo, hi = seed
    chosen: set[int] = set()
    grew = True
    while grew:
        grew = False
        for i, (_, _, (a, b)) in enumerate(edges):
            if i not in chosen and a <= hi + EPS and b >= lo - EPS:  # overlaps or joins end to end
                chosen.add(i)
                lo, hi = min(lo, a), max(hi, b)
                grew = True
    before = [edges[i][0] for i in sorted(chosen) if edges[i][1]]
    after = [edges[i][0] for i in sorted(chosen) if not edges[i][1]]
    fp = floor.footprint
    external: Literal["low", "high"] | None = None
    if abs(_lo(fp, axis) - coord) < EPS:
        external = "low"
    elif abs(_hi(fp, axis) - coord) < EPS:
        external = "high"
    full = span_of(fp, axis)
    spans_b = _merge([edges[i][2] for i in chosen if edges[i][1]])
    spans_a = _merge([edges[i][2] for i in chosen if not edges[i][1]])

    def same(s1: list[tuple[float, float]], s2: tuple[float, float]) -> bool:
        return len(s1) == 1 and abs(s1[0][0] - s2[0]) < EPS and abs(s1[0][1] - s2[1]) < EPS

    ok = False
    if external == "low":
        ok = not before and same(spans_a, full)
    elif external == "high":
        ok = not after and same(spans_b, full)
    elif spans_b and spans_a:
        ok = len(spans_b) == 1 and len(spans_a) == 1 and same(spans_b, spans_a[0])
    if not ok:
        names = ", ".join(label(floor, n) for n in dict.fromkeys(before + after))
        raise EditRefused(
            "wall_not_straight",
            f"This wall is not one straight wall with the same rooms on both ends ({names}). "
            "Moving it would leave a step in a neighbouring room, which this engine cannot draw.",
        )
    return Run(floor.level, axis, coord, before, after, external)


def shift_run(floor: Floor, run: Run, delta: float) -> Shift:
    """Move the run by delta metres along its axis, in place."""
    a = run.axis
    for n in run.before:
        r = parts(floor)[n]
        _set(floor, n, _with(r, a, _lo(r, a), _hi(r, a) + delta))
    for n in run.after:
        r = parts(floor)[n]
        _set(floor, n, _with(r, a, _lo(r, a) + delta, _hi(r, a)))
    fp = floor.footprint
    if run.external == "low":
        floor.footprint = _with(fp, a, _lo(fp, a) + delta, _hi(fp, a))
    elif run.external == "high":
        floor.footprint = _with(fp, a, _lo(fp, a), _hi(fp, a) + delta)
    return Shift(
        run.level,
        a,
        run.coord,
        round(run.coord + delta, GRID_DP),
        list(dict.fromkeys(run.before + run.after)),
        run.external is not None,
    )


def edge_of(rect: Rect, side: Side) -> tuple[Axis, float, int]:
    """(axis, coordinate, outward sign) of one side of a rectangle."""
    return {
        "left": ("x", rect.x, -1),
        "right": ("x", rect.x + rect.w, 1),
        "front": ("y", rect.y, -1),
        "rear": ("y", rect.y + rect.d, 1),
    }[side]  # type: ignore[return-value]


def _check_stairs_equal(opt: LayoutOption) -> None:
    stairs = [f.stair for f in opt.floors if f.stair is not None]
    if any(s != stairs[0] for s in stairs):
        raise EditRefused(
            "stair_mismatch", "The stair is not in the same place on every floor, so it cannot move."
        )


def move_run(
    opt: LayoutOption, level: int, axis: Axis, coord: float, seed: tuple[float, float], delta: float
) -> tuple[LayoutOption, Report]:
    """Move the wall run through `seed` on floor `level` by delta metres (signed along the axis),
    with everything that has to move with it. Returns a new layout; `opt` is untouched. The result is
    validated by invariants.validate_edit, which the caller runs."""
    new = opt.model_copy(deep=True)
    _check_stairs_equal(new)
    report = Report()
    queue = [(level, axis, coord, seed)]
    done: set[tuple[int, Axis, float]] = set()
    while queue:
        lv, ax, c, sd = queue.pop(0)
        if (lv, ax, round(c, GRID_DP)) in done:
            continue
        done.add((lv, ax, round(c, GRID_DP)))
        floor = new.floors[lv]
        run = find_run(floor, ax, c, sd)
        # decide what else has to move, from the run as it was
        stair_in_run = STAIR in run.before + run.after
        report.shifts.append(shift_run(floor, run, delta))
        if stair_in_run:
            for other in new.floors:
                if other.level != lv and other.stair is not None:
                    st = other.stair
                    queue.append((other.level, ax, c, span_of(st, ax)))
        if run.external is not None:
            outward = (delta > 0) == (run.external == "high")
            for other in new.floors:
                if other.level == lv:
                    continue
                edge = _lo(other.footprint, ax) if run.external == "low" else _hi(other.footprint, ax)
                flush = abs(edge - c) < EPS
                must = (other.level > lv and not outward) or (other.level < lv and outward)
                if flush and must:
                    queue.append((other.level, ax, c, span_of(other.footprint, ax)))
    _check_stairs_equal(new)
    return new, report
