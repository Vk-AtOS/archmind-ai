"""Walls and openings derived from a layout. One source for drawings, quantities and IFC so they agree.

Centreline model: walls run along room/corridor/stair edges; rooms keep their centreline areas.
"""

import math
from typing import Literal

from pydantic import BaseModel, computed_field

from archmind.design.geometry import EXT_THICKNESS, GRID_DP, INT_THICKNESS
from archmind.design.geometry import STOREY_HEIGHT as STOREY_HEIGHT
from archmind.design.layout import Floor

DOOR_W = {"bathroom": 0.75}
DOOR_W_DEFAULT = 0.9
ENTRANCE_W = 1.0
DOOR_H = 2.1
WINDOW_H, WINDOW_SILL = 1.2, 0.9
WINDOW_W = {"bathroom": 0.75}  # 0.75 x 1.2 m = 0.9 sq m
WINDOW_W_DEFAULT = 1.2
# What windows are drawn to: area as a share of the clear floor area (ARCH-172). The checks compare
# the result with the project's rule pack, so a stricter pack fails there instead of passing quietly.
WINDOW_RATIO = {"kitchen": 1.25 / 6}
WINDOW_RATIO_DEFAULT = 1 / 6
WINDOW_MARGIN = 0.2  # kept clear at each end of the wall between centrelines (more than half a wall)


class Wall(BaseModel):
    id: str
    floor: int
    x1: float
    y1: float
    x2: float
    y2: float
    external: bool

    @property
    def length(self) -> float:
        return abs(self.x2 - self.x1) + abs(self.y2 - self.y1)

    @computed_field  # type: ignore[prop-decorator]
    @property
    def thickness(self) -> float:
        return EXT_THICKNESS if self.external else INT_THICKNESS


class Opening(BaseModel):
    id: str
    floor: int
    kind: Literal["door", "window"]
    room_id: str
    x: float  # centre point on the wall line
    y: float
    width: float
    horizontal: bool  # wall runs along x


def _union(intervals: list[tuple[float, float]]) -> list[tuple[float, float]]:
    out: list[tuple[float, float]] = []
    for a, b in sorted(intervals):
        if out and a <= out[-1][1] + 1e-6:
            out[-1] = (out[-1][0], max(out[-1][1], b))
        else:
            out.append((a, b))
    return out


def _stair_mouth(floor: Floor) -> tuple[float, float, float] | None:
    """(y, x from, x to) of the edge the stairs share with the corridor, which stays open."""
    s, c = floor.stair, floor.corridor
    if s is None or c is None:
        return None
    a, b = max(s.x, c.x), min(s.x + s.w, c.x + c.w)
    if b - a < 1e-6:
        return None
    if abs(s.y - c.y - c.d) < 1e-6:
        return round(s.y, GRID_DP), round(a, GRID_DP), round(b, GRID_DP)
    if abs(s.y + s.d - c.y) < 1e-6:
        return round(c.y, GRID_DP), round(a, GRID_DP), round(b, GRID_DP)
    return None


def stair_is_open(floor: Floor) -> bool:
    mouth = _stair_mouth(floor)
    if mouth is None:
        return False
    y, a, b = mouth
    return not any(w.y1 == w.y2 == y and w.x1 < b - 1e-6 and w.x2 > a + 1e-6 for w in walls(floor))


def walls(floor: Floor) -> list[Wall]:
    fp = floor.footprint
    mouth = _stair_mouth(floor)
    rects = [r.rect for r in floor.rooms] + [x for x in (floor.corridor, floor.stair) if x is not None]
    lines: dict[tuple[str, float], list[tuple[float, float]]] = {}
    for r in rects + [fp]:
        for y in (r.y, r.y + r.d):
            lines.setdefault(("h", round(y, GRID_DP)), []).append(
                (round(r.x, GRID_DP), round(r.x + r.w, GRID_DP))
            )
        for x in (r.x, r.x + r.w):
            lines.setdefault(("v", round(x, GRID_DP)), []).append(
                (round(r.y, GRID_DP), round(r.y + r.d, GRID_DP))
            )
    out: list[Wall] = []
    for (axis, c), spans in sorted(lines.items()):
        pieces = _union(spans)
        if mouth and axis == "h" and c == mouth[0]:
            pieces = [p for a, b in pieces for p in ((a, min(b, mouth[1])), (max(a, mouth[2]), b))]
        for a, b in pieces:
            if b - a < 1e-6:
                continue
            ext = (
                axis == "h"
                and (abs(c - fp.y) < 1e-6 or abs(c - (fp.y + fp.d)) < 1e-6)
                or axis == "v"
                and (abs(c - fp.x) < 1e-6 or abs(c - (fp.x + fp.w)) < 1e-6)
            )
            x1, y1, x2, y2 = (a, c, b, c) if axis == "h" else (c, a, c, b)
            out.append(
                Wall(
                    id=f"F{floor.level}-W{len(out) + 1}",
                    floor=floor.level,
                    x1=x1,
                    y1=y1,
                    x2=x2,
                    y2=y2,
                    external=ext,
                )
            )
    return out


def window_area(floor: Floor, room_id: str) -> tuple[float, float]:
    """(total, largest single) window area of a room in square metres."""
    found = [o.width * WINDOW_H for o in openings(floor) if o.room_id == room_id and o.kind == "window"]
    return sum(found), max(found, default=0.0)


def _window_widths(need: float, usual: float, caps: list[float]) -> list[float]:
    """Share the width a room needs over its walls. Short walls fill first and the rest make up the
    difference. No window is narrower than usual unless its wall is too short."""
    out = [0.0] * len(caps)
    for n, i in enumerate(sorted(range(len(caps)), key=lambda i: caps[i])):
        share = need / (len(caps) - n)
        width = max(min(caps[i], max(usual, math.ceil(share * 100 - 1e-9) / 100)), 0.0)
        out[i] = math.floor(width * 100 + 1e-9) / 100
        need = max(need - out[i], 0.0)
    return out


def openings(floor: Floor) -> list[Opening]:
    fp = floor.footprint
    out: list[Opening] = []
    t, c = floor.terrace, floor.corridor
    # The corridor leads out to the terrace. A strip narrower than the door itself is a ledge nobody can
    # step onto (an edit that moves one floor's wall a few millimetres makes one), so it gets no door.
    if t is not None and c is not None and t.w >= DOOR_W_DEFAULT - 1e-9:
        out.append(
            Opening(
                id=f"F{floor.level}-Terrace-D",
                floor=floor.level,
                kind="door",
                room_id=f"F{floor.level}-Terrace",
                x=fp.x if t.x < fp.x else round(fp.x + fp.w, GRID_DP),
                y=c.y + c.d / 2,
                width=DOOR_W_DEFAULT,
                horizontal=False,
            )
        )
    for r in floor.rooms:
        rc = r.rect
        cx, cy = rc.x + rc.w / 2, rc.y + rc.d / 2
        if r.door_side is not None:
            y = rc.y + rc.d if r.door_side == "rear" else rc.y
            w = DOOR_W.get(r.type, DOOR_W_DEFAULT)
            out.append(
                Opening(
                    id=f"{r.id}-D",
                    floor=r.floor,
                    kind="door",
                    room_id=r.id,
                    x=cx,
                    y=y,
                    width=w,
                    horizontal=True,
                )
            )
        # One window per external edge that has a gap to the boundary; entrance door on the front
        # edge of the ground-floor living room.
        edges = [
            ("front", abs(rc.y - fp.y) < 1e-6, cx, rc.y, True, rc.w),
            ("rear", abs(rc.y + rc.d - fp.y - fp.d) < 1e-6, cx, rc.y + rc.d, True, rc.w),
            ("left", abs(rc.x - fp.x) < 1e-6, rc.x, cy, False, rc.d),
            ("right", abs(rc.x + rc.w - fp.x - fp.w) < 1e-6, rc.x + rc.w, cy, False, rc.d),
        ]
        open_edges = [e for e in edges if e[1] and e[0] not in floor.closed_sides]
        entrance = r.type == "living" and r.floor == 0
        door_zone = ENTRANCE_W + WINDOW_MARGIN
        caps = [
            # The entrance sits at one end of the front wall, and the window gets the rest.
            span - 2 * WINDOW_MARGIN - (door_zone if entrance and side == "front" else 0)
            for side, _, _, _, _, span in open_edges
        ]
        need = floor.clear(rc).area * WINDOW_RATIO.get(r.type, WINDOW_RATIO_DEFAULT) / WINDOW_H
        widths = _window_widths(need, WINDOW_W.get(r.type, WINDOW_W_DEFAULT), caps)
        for (side, _, x, y, horiz, _span), width in zip(open_edges, widths, strict=True):
            if entrance and side == "front":
                out.append(
                    Opening(
                        id=f"{r.id}-ENT",
                        floor=r.floor,
                        kind="door",
                        room_id=r.id,
                        x=rc.x + WINDOW_MARGIN + ENTRANCE_W / 2,
                        y=y,
                        width=ENTRANCE_W,
                        horizontal=horiz,
                    )
                )
                x += door_zone / 2
            if width > 0.3:
                out.append(
                    Opening(
                        id=f"{r.id}-W{side}",
                        floor=r.floor,
                        kind="window",
                        room_id=r.id,
                        x=x,
                        y=y,
                        width=width,
                        horizontal=horiz,
                    )
                )
    return out
