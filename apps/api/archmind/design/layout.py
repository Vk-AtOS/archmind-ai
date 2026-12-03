"""Constraint-based layout generator (ARCH-148). Deterministic: same brief + seed -> same options.

Each floor is a footprint rectangle split into a front band, a corridor and a rear band. Rooms fill
each band left to right with widths proportional to their target areas. Candidates that fail any hard
rule (check engine) are discarded; the rest are scored on soft goals.
"""

import math
import random
from typing import Literal, Self

from pydantic import BaseModel, Field, model_validator

from archmind.design.brief import DEFAULT_AREA, DesignBrief
from archmind.design.geometry import EPS, EXT_THICKNESS, GRID_DP, INT_THICKNESS, Rect
from archmind.design.rules import RulePack, load_pack
from archmind.design.stairs import stair_size

GENERATOR_VERSION = "0.9.0"
Side = Literal["front", "rear"]
PlotSide = Literal["front", "rear", "left", "right"]
# ponytail: our own default, not a bylaw; move to the rule pack once the bye-law is sourced.
MIN_WINDOW_GAP = 0.6  # outer wall face to plot boundary


class Room(BaseModel):
    id: str
    type: str
    name: str
    floor: int
    rect: Rect
    target_area_m2: float
    door_side: Side | None = None  # side facing the corridor


class Floor(BaseModel):
    level: int
    footprint: Rect  # centreline of the external walls
    corridor: Rect | None
    stair: Rect | None
    rooms: list[Room]
    terrace: Rect | None = None  # open roof of the floor below, worked out on load
    closed_sides: list[PlotSide] = Field(default_factory=list)  # too close to the boundary for windows

    @property
    def outer(self) -> Rect:
        """Outside face of the external walls: what setbacks, coverage and FAR are measured to."""
        return self.footprint.grow(EXT_THICKNESS / 2)

    def clear(self, r: Rect) -> Rect:
        """Usable size between wall faces. Layout rectangles run to wall centrelines, so each side
        loses half an external wall on the footprint edge, or half a partition inside it."""
        fp = self.footprint

        def half(a: float, edge: float) -> float:
            return (EXT_THICKNESS if abs(a - edge) < EPS else INT_THICKNESS) / 2

        left, front = half(r.x, fp.x), half(r.y, fp.y)
        right, rear = half(r.x + r.w, fp.x + fp.w), half(r.y + r.d, fp.y + fp.d)
        return Rect(x=r.x + left, y=r.y + front, w=r.w - left - right, d=r.d - front - rear)


class Score(BaseModel):
    total: float
    adjacency: float
    living_at_front: float
    area_match: float
    efficiency: float


def _terrace(below: Rect, fp: Rect) -> Rect | None:
    """The strip of roof beside a narrower upper floor, between wall centrelines."""
    left, right = fp.x - below.x, below.x + below.w - fp.x - fp.w
    if max(left, right) < 0.01:
        return None
    if left > right:
        return Rect(x=below.x, y=below.y, w=round(left, GRID_DP), d=below.d)
    return Rect(x=round(fp.x + fp.w, GRID_DP), y=below.y, w=round(right, GRID_DP), d=below.d)


class LayoutOption(BaseModel):
    id: str
    seed: int
    generator_version: str = GENERATOR_VERSION
    rule_pack: str
    plot: Rect
    floors: list[Floor]
    score: Score | None = None

    @model_validator(mode="after")
    def _close_sides(self) -> Self:
        """Worked out on every load, so saved designs, drawings, IFC and quantities all agree."""
        for f in self.floors:
            o, p = f.outer, self.plot
            gaps: dict[PlotSide, float] = {
                "rear": p.y + p.d - o.y - o.d,
                "left": o.x - p.x,
                "right": p.x + p.w - o.x - o.w,
            }  # the front faces the road, so it always stays open
            f.closed_sides = [s for s, gap in gaps.items() if gap < MIN_WINDOW_GAP - 1e-6]
        for below, f in zip(self.floors, self.floors[1:], strict=False):
            f.terrace = _terrace(below.footprint, f.footprint)
        return self


MIN_FOOTPRINT_DEPTH = 7.0  # two bands of ~3 m plus a corridor
TARGET_DEPTH = 8.0  # preferred depth: bands of ~3.5 m
# Rooms vs gross floor area. The roomy values leave space for walls and the stairs beside the rear rooms;
# the tight one still fits small plots. Each attempt tries one.
# ponytail: tune from partner-rated layouts (ARCH-155).
NET_RATIOS = (0.64, 0.70, 0.76, 0.82)


STAIR_WALLS = (EXT_THICKNESS + INT_THICKNESS) / 2  # an outer wall on one side, a partition on the other


def _stair_w(pack: RulePack) -> float:
    """Stair width between wall centrelines, rounded up to the 1 cm grid."""
    return math.ceil((stair_size(pack).width + STAIR_WALLS) * 100 - 1e-9) / 100


def _footprint(
    brief: DesignBrief,
    pack: RulePack,
    per_floor: list[list[tuple[str, str, float]]],
    target_depth: float = TARGET_DEPTH,
    net_ratio: float = NET_RATIOS[0],
) -> Rect:
    """Footprint sized to the largest floor's room programme: width first (so wide plots do not
    stretch rooms), then depth, capped by setbacks, coverage and floor-area ratio."""
    # Room coordinates are on a 1 cm grid, so the footprint origin snaps up to it (a 3.003 m setback,
    # e.g. 9.85 ft, starts the house at 3.01 m) and the usable size shrinks by the same amount.
    # Without this, rooms sat up to 5 mm outside the footprint and every candidate was rejected.
    # The footprint is the wall centreline, so it also stays half a wall inside every setback line.
    half = EXT_THICKNESS / 2
    x0 = math.ceil((brief.setbacks.left + half) * 100 - 1e-9) / 100
    y0 = math.ceil((brief.setbacks.front + half) * 100 - 1e-9) / 100
    bw = math.floor((brief.plot_width_m - brief.setbacks.right - half - x0) * 100 + 1e-9) / 100
    bd = math.floor((brief.plot_depth_m - brief.setbacks.rear - half - y0) * 100 + 1e-9) / 100
    plot_area = brief.plot_width_m * brief.plot_depth_m
    stair = _stair_w(pack) * (stair_size(pack).length + STAIR_WALLS) if brief.floors > 1 else 0.0
    need = max(sum(r[2] for r in rooms) for rooms in per_floor) / net_ratio + stair
    max_outer = min(
        pack.value("coverage.max", 1.0) * plot_area,
        pack.value("far.max", 99.0) * plot_area / brief.floors,
    )
    # A shallow plot cannot reach the target depth, so the house has to be wider instead.
    width = min(bw, round(need / min(target_depth, bd), 2))
    max_depth = min(max_outer / (width + EXT_THICKNESS) - EXT_THICKNESS, bd)
    max_depth = math.floor(max_depth * 100 + 1e-9) / 100  # rounding up could break the area limit
    depth = min(round(max(need / width, MIN_FOOTPRINT_DEPTH), 2), max_depth)
    return Rect(x=x0, y=y0, w=width, d=depth)


MIN_TERRACE_W = 1.0  # a narrower strip is not worth a step in the wall
MAX_ROOM_RATIO = 2.0  # clear area over target


def _upper_footprint(
    fp: Rect, rooms: list[tuple[str, str, float]], net_ratio: float, stair_w: float | None
) -> Rect:
    """Upper floor as wide as its own rooms need. It shrinks on the side away from the stairs, so they
    stay above each other, and the rest becomes a terrace."""
    if stair_w is None:
        return fp
    need = sum(r[2] for r in rooms) / net_ratio + stair_w * fp.d / 2
    width = round(max(need / fp.d, stair_w + WET_MIN_W), 2)
    if fp.w - width < MIN_TERRACE_W:
        return fp
    return Rect(x=round(fp.x + fp.w - width, 2), y=fp.y, w=width, d=fp.d)


def _oversized(opt: LayoutOption) -> bool:
    return any(
        f.clear(r.rect).area > MAX_ROOM_RATIO * max(r.target_area_m2, DEFAULT_AREA[r.type])
        for f in opt.floors
        for r in f.rooms
    )


KITCHEN_DINING_AREA = 9.0  # usual kitchen size when people also eat in it


def _room_list(brief: DesignBrief) -> list[tuple[str, str, float]]:
    """(type, name, target area) for every requested room, numbered by type."""
    out: list[tuple[str, str, float]] = []
    usual = dict(DEFAULT_AREA)
    if not any(req.type == "dining" for req in brief.rooms):
        usual["kitchen"] = KITCHEN_DINING_AREA
    for req in brief.rooms:
        for i in range(req.count):
            name = req.type.capitalize() + (f" {i + 1}" if req.count > 1 else "")
            out.append((req.type, name, req.target_area_m2 or usual[req.type]))
    return out


def _split_floors(rooms: list[tuple[str, str, float]], floors: int) -> list[list[tuple[str, str, float]]]:
    if floors == 1:
        return [rooms]
    social = {"living", "dining", "kitchen"}
    ground = [r for r in rooms if r[0] in social]
    upper = [r for r in rooms if r[0] == "bedroom"]
    baths = [r for r in rooms if r[0] == "bathroom"]
    ground.append(baths[0])  # one bathroom on the ground floor
    upper.extend(baths[1:])
    if not upper:  # nothing to put upstairs: keep a single usable floor plus stair landing
        upper, ground = ground[len(ground) // 2 :], ground[: len(ground) // 2]
    return [ground, upper]


WET_MIN_W = 1.5


def _room(level: int, rtype: str, name: str, target: float, rect: Rect, door: Side | None) -> Room:
    return Room(
        id=f"F{level}-{name.replace(' ', '')}",
        type=rtype,
        name=name,
        floor=level,
        rect=rect,
        target_area_m2=target,
        door_side=door,
    )


def _fill_band(band: Rect, rooms: list[tuple[str, str, float]], level: int, door: Side | None) -> list[Room]:
    """Bathrooms share one stacked column (a wet wall); other rooms split the rest of the band
    width in proportion to their target areas."""
    wet = [r for r in rooms if r[0] == "bathroom"]
    dry = [r for r in rooms if r[0] != "bathroom"]
    out: list[Room] = []
    x = band.x
    if wet:
        col_w = round(max(WET_MIN_W, sum(r[2] for r in wet) / band.d), 2)
        col_w = band.w if not dry else min(col_w, band.w)
        each_d = round(band.d / len(wet), 2)
        for i, (rtype, name, target) in enumerate(wet):
            d = round(band.d - each_d * i, 2) if i == len(wet) - 1 else each_d
            out.append(
                _room(
                    level, rtype, name, target, Rect(x=x, y=round(band.y + each_d * i, 2), w=col_w, d=d), door
                )
            )
        x = round(x + col_w, 2)
    total = sum(r[2] for r in dry)
    rest_w = band.x + band.w - x
    for i, (rtype, name, target) in enumerate(dry):
        w = band.x + band.w - x if i == len(dry) - 1 else round(rest_w * target / total, 2)
        out.append(
            _room(level, rtype, name, target, Rect(x=round(x, 2), y=band.y, w=round(w, 2), d=band.d), door)
        )
        x += w
    return out


def _keep_together(band: list[tuple[str, str, float]], a: str, b: str) -> None:
    """Reorder in place so room type b sits immediately after room type a (shared wall)."""
    ia = next((i for i, r in enumerate(band) if r[0] == a), None)
    ib = next((i for i, r in enumerate(band) if r[0] == b), None)
    if ia is None or ib is None:
        return
    room = band.pop(ib)
    ia = next(i for i, r in enumerate(band) if r[0] == a)
    band.insert(ia + 1, room)


def _floor(
    fp: Rect,
    level: int,
    rooms: list[tuple[str, str, float]],
    split: float,
    rng: random.Random,
    corridor_w: float,
    stair_w: float | None,
) -> Floor:
    rooms = list(rooms)
    rng.shuffle(rooms)
    if level == 0:  # prefer living room at the front on the ground floor
        rooms.sort(key=lambda r: r[0] != "living")
    if len(rooms) <= 2 and stair_w is None:
        single = _fill_band(fp, rooms, level, None)
        return Floor(level=level, footprint=fp, corridor=None, stair=None, rooms=single)
    front_d = round((fp.d - corridor_w) * split, 2)
    rear_d = round(fp.d - corridor_w - front_d, 2)
    front = Rect(x=fp.x, y=fp.y, w=fp.w, d=front_d)
    corridor = Rect(x=fp.x, y=fp.y + front_d, w=fp.w, d=corridor_w)
    rear = Rect(x=fp.x, y=fp.y + front_d + corridor_w, w=fp.w, d=rear_d)
    stair_rect = None
    if stair_w is not None:  # stair at the right end of the rear band, same place on every floor
        stair_rect = Rect(x=round(fp.x + fp.w - stair_w, 2), y=rear.y, w=stair_w, d=rear_d)
        rear = Rect(x=rear.x, y=rear.y, w=round(rear.w - stair_w, 2), d=rear.d)
    # Alternate rooms between bands by area so both bands carry similar load.
    front_rooms: list[tuple[str, str, float]] = []
    rear_rooms: list[tuple[str, str, float]] = []
    # Kitchen and dining go in the same band, side by side (they share a wall and a door path).
    pair = {"kitchen", "dining"}
    for r in rooms:
        if r[0] in pair:
            partner = next(
                (b for b in (front_rooms, rear_rooms) if any(x[0] in pair - {r[0]} for x in b)), None
            )
            if partner is not None:
                partner.append(r)
                continue
        fa = sum(x[2] for x in front_rooms) / max(front.area, 1e-9)
        ra = sum(x[2] for x in rear_rooms) / max(rear.area, 1e-9)
        (front_rooms if fa <= ra else rear_rooms).append(r)
    if not rear_rooms:
        rear_rooms.append(front_rooms.pop())
    for band in (front_rooms, rear_rooms):
        _keep_together(band, "kitchen", "dining")
    return Floor(
        level=level,
        footprint=fp,
        corridor=corridor,
        stair=stair_rect,
        rooms=_fill_band(front, front_rooms, level, "rear") + _fill_band(rear, rear_rooms, level, "front"),
    )


def _score(opt: LayoutOption) -> Score:
    rooms = [r for f in opt.floors for r in f.rooms]
    by_type: dict[str, list[Room]] = {}
    for r in rooms:
        by_type.setdefault(r.type, []).append(r)
    pairs = [("kitchen", "dining"), ("dining", "living"), ("kitchen", "living")]
    wanted = [(a, b) for a, b in pairs if a in by_type and b in by_type]
    met = sum(any(x.rect.touches(y.rect) for x in by_type[a] for y in by_type[b]) for a, b in wanted)
    adjacency = met / len(wanted) if wanted else 1.0
    ground = opt.floors[0]
    living = by_type.get("living", [])
    living_at_front = 1.0 if living and living[0].rect.y <= ground.footprint.y + 1e-6 else 0.0
    clear = [(f.clear(r.rect).area, r.target_area_m2) for f in opt.floors for r in f.rooms]
    area_match = 1 - sum(abs(a - target) / target for a, target in clear) / len(clear)
    used = sum(a for a, _ in clear)
    efficiency = used / sum(f.footprint.area for f in opt.floors)
    total = 0.35 * adjacency + 0.15 * living_at_front + 0.3 * max(area_match, 0) + 0.2 * efficiency
    return Score(
        total=round(total, 4),
        adjacency=round(adjacency, 4),
        living_at_front=living_at_front,
        area_match=round(area_match, 4),
        efficiency=round(efficiency, 4),
    )


def _mirror(floor: Floor, fp: Rect) -> Floor:
    """Flip a floor left-right inside the ground footprint, so the floors stay lined up."""

    def flip(r: Rect) -> Rect:
        return Rect(x=round(2 * fp.x + fp.w - r.x - r.w, 2), y=r.y, w=r.w, d=r.d)

    rooms = [r.model_copy(update={"rect": flip(r.rect)}) for r in floor.rooms]
    return floor.model_copy(
        update={
            "footprint": flip(floor.footprint),
            "rooms": rooms,
            "corridor": flip(floor.corridor) if floor.corridor else None,
            "stair": flip(floor.stair) if floor.stair else None,
        }
    )


def _signature(opt: LayoutOption, mirrored: bool) -> tuple[object, ...]:
    """What makes two options genuinely different to a client: proportions, which rooms face the
    road, and which side the stair/wet wall is on."""
    g = opt.floors[0]
    front = tuple(sorted(r.type for r in g.rooms if abs(r.rect.y - g.footprint.y) < 1e-6))
    return (g.footprint.w, g.footprint.d, front, mirrored)


def generate(brief: DesignBrief, n: int = 3, seed: int = 0, attempts: int = 90) -> list[LayoutOption]:
    """Return up to n options that pass every hard rule and differ in a meaningful way
    (best per signature), best score first."""
    from archmind.design.checks import hard_failures  # local import: checks imports layout types

    pack = load_pack(brief.rule_pack).for_plot(brief.plot_width_m, brief.plot_depth_m)
    per_floor = _split_floors(_room_list(brief), brief.floors)
    corridor_w = round(pack.value("corridor.width.min", 1.0) + INT_THICKNESS + 0.005, 2)  # 1 cm grid, up
    stair_w = _stair_w(pack) if brief.floors > 1 else None
    plot = Rect(x=0, y=0, w=brief.plot_width_m, d=brief.plot_depth_m)
    found: dict[str, tuple[float, int, tuple[object, ...], LayoutOption]] = {}
    for k in range(attempts):
        rng = random.Random(seed * 10_000 + k)
        net_ratio = NET_RATIOS[k % len(NET_RATIOS)]
        fp = _footprint(brief, pack, per_floor, rng.choice([7.5, 8.5, 9.5]), net_ratio)
        split = rng.choice([0.45, 0.5, 0.525, 0.55, 0.6])
        mirrored = rng.random() < 0.5
        floors = [
            _floor(
                _upper_footprint(fp, rooms, net_ratio, stair_w) if lvl else fp,
                lvl,
                rooms,
                split,
                rng,
                corridor_w,
                stair_w,
            )
            for lvl, rooms in enumerate(per_floor)
        ]
        if mirrored:
            floors = [_mirror(f, fp) for f in floors]
        opt = LayoutOption(id="", seed=seed * 10_000 + k, rule_pack=pack.id, plot=plot, floors=floors)
        if hard_failures(opt, brief, pack):
            continue
        score = _score(opt)
        opt.score = score
        key = "|".join(
            f"{r.name}@{r.rect.x},{r.rect.y},{r.rect.w},{r.rect.d}" for f in floors for r in f.rooms
        )
        if key not in found:
            found[key] = (score.total, opt.seed, _signature(opt, mirrored), opt)
    # Oversized rooms are only offered when nothing else works.
    sensible = [t for t in found.values() if not _oversized(t[3])]
    by_score = sorted(sensible or found.values(), key=lambda t: (-t[0], t[1]))
    # Fill n slots in passes: first options that differ in proportions or road-facing rooms, then
    # mirror images, then any other distinct layout.
    picked: list[tuple[tuple[object, ...], LayoutOption]] = []
    for depth in (3, 4, 0):  # 0 = no diversity requirement
        for _, _, sig, o in by_score:
            if len(picked) >= n or any(o is p for _, p in picked):
                continue
            if depth and any(s[:depth] == sig[:depth] for s, _ in picked):
                continue
            picked.append((sig, o))
    ranked = [o for _, o in picked]
    for i, o in enumerate(ranked):
        o.id = f"option-{i + 1}"
    return ranked
