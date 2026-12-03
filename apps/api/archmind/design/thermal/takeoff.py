"""Geometry take-off from a LayoutOption (ARCH-199). SI units, floats, nothing rounded.

External wall lengths come from the floor footprint, not from `walls()`: that function snaps wall ends
to the 1 cm grid, which would hide a 1 mm change. `walls()` is used in the tests to check the two agree.
Windows and external doors come from `openings()`. Storey height and wall thickness are the ones the
quantity engine uses (geometry.STOREY_HEIGHT, EXT_THICKNESS).
"""

from archmind.design.geometry import EXT_THICKNESS, STOREY_HEIGHT, Rect
from archmind.design.layout import Floor, LayoutOption
from archmind.design.thermal.schema import COMPASS, Compass, Orientation, Takeoff
from archmind.design.walls import DOOR_H, WINDOW_H, openings

DEFAULT_FRONT_FACES: Compass = "S"
_DEG: dict[str, int] = {"N": 0, "E": 90, "S": 180, "W": 270}
_NAME = {0: "N", 90: "E", 180: "S", 270: "W"}


def facing(front_faces: str) -> dict[str, Compass]:
    """Compass side each plan side faces. The plan has the road (front) at the bottom and x to the right,
    so with the front facing south the left side faces west and the right side faces east."""
    if front_faces not in _DEG:
        raise ValueError(f"front_faces must be one of N, E, S, W, not {front_faces!r}")
    f = _DEG[front_faces]
    side = {"front": f, "rear": (f + 180) % 360, "left": (f + 90) % 360, "right": (f - 90) % 360}
    return {k: _NAME[v] for k, v in side.items()}  # type: ignore[misc]


def orientation(front_faces: str, given: bool) -> Orientation:
    note = (
        f"Front of the plot faces {front_faces}, as stated by the caller."
        if given
        else f"The brief has no plot orientation. The front is assumed to face {front_faces}; "
        "pick the real direction to change this."
    )
    return Orientation(front_faces=front_faces, assumed=not given, note=note, facing=facing(front_faces))  # type: ignore[arg-type]


def _side(o_x: float, o_y: float, horizontal: bool, fp: Rect) -> str:
    """Which footprint edge an opening sits on: the nearest one (positions may be rounded)."""
    if horizontal:
        return "front" if abs(o_y - fp.y) <= abs(o_y - (fp.y + fp.d)) else "rear"
    return "left" if abs(o_x - fp.x) <= abs(o_x - (fp.x + fp.w)) else "right"


def _overlap(a: Rect, b: Rect) -> float:
    w = min(a.x + a.w, b.x + b.w) - max(a.x, b.x)
    d = min(a.y + a.d, b.y + b.d) - max(a.y, b.y)
    return max(w, 0.0) * max(d, 0.0)


def _external_openings(f: Floor) -> list[tuple[str, str, float]]:
    """(kind, plan side, area) of windows and of the entrance and terrace doors. Doors from rooms to the
    corridor are internal and left out."""
    out: list[tuple[str, str, float]] = []
    for o in openings(f):
        if o.kind == "window":
            area = o.width * WINDOW_H
        elif o.id.endswith("-ENT") or o.id.endswith("Terrace-D"):
            area = o.width * DOOR_H
        else:
            continue
        out.append((o.kind, _side(o.x, o.y, o.horizontal, f.footprint), area))
    return out


def take_off(layout: LayoutOption, front_faces: str = DEFAULT_FRONT_FACES) -> Takeoff:
    face = facing(front_faces)
    gross = dict.fromkeys(COMPASS, 0.0)
    win = dict.fromkeys(COMPASS, 0.0)
    door = dict.fromkeys(COMPASS, 0.0)
    roof = floor_area = volume = 0.0
    for i, f in enumerate(layout.floors):
        fp = f.footprint
        for side, length in (("front", fp.w), ("rear", fp.w), ("left", fp.d), ("right", fp.d)):
            gross[face[side]] += length * STOREY_HEIGHT
        for kind, side, area in _external_openings(f):
            (win if kind == "window" else door)[face[side]] += area
        inner = (fp.w - EXT_THICKNESS) * (fp.d - EXT_THICKNESS)  # between inner wall faces
        floor_area += inner
        volume += inner * STOREY_HEIGHT
        above = layout.floors[i + 1].outer if i + 1 < len(layout.floors) else None
        roof += f.outer.area - (_overlap(f.outer, above) if above is not None else 0.0)
    net = {c: gross[c] - win[c] - door[c] for c in COMPASS}
    ground = layout.floors[0].footprint
    return Takeoff(
        wall_area_net_m2=net,
        wall_area_gross_m2=gross,
        window_area_m2=win,
        door_area_m2=door,
        roof_area_m2=roof,
        ground_floor_area_m2=(ground.w - EXT_THICKNESS) * (ground.d - EXT_THICKNESS),
        floor_area_m2=floor_area,
        heated_volume_m3=volume,
        storey_height_m=STOREY_HEIGHT,
    )
