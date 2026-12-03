"""Typed edit operations and the refusal type (ARCH-200). Lengths in the operations are millimetres."""

from decimal import Decimal
from typing import Annotated, Literal

from pydantic import BaseModel, Field

Side = Literal["front", "rear", "left", "right"]
MAX_MOVE_MM = 50_000.0  # nothing on a house plot moves further than this in one edit

# Refusal codes. A client may switch on these; the message is plain English for people.
CODES = (
    "unknown_room",  # the room id is not in this option
    "unknown_floor",  # the floor level does not exist
    "no_change",  # the edit would change nothing
    "bad_distance",  # not a number, too large, or finer than 0.1 mm
    "wall_not_straight",  # the wall has a different face on each side, so moving it would leave a step
    "room_too_small",  # a room, corridor or stair would shrink below the smallest size this engine draws
    "outside_plot",  # a wall would leave the plot
    "upper_overhangs",  # an upper floor would stick out past the floor below
    "stair_mismatch",  # the stair is not the same on every floor, so it cannot move
    "overlap",  # safety net: two parts of a floor would overlap
    "gap",  # safety net: a floor would no longer be covered by its rooms
    "invalid_brief",  # the changed brief is not a valid brief
    "no_layout",  # nothing could be generated for the changed brief
)


class EditRefused(Exception):
    """An edit that breaks a geometric invariant. Never raised because a rule check fails."""

    def __init__(self, code: str, message: str) -> None:
        super().__init__(message)
        assert code in CODES, code
        self.code = code
        self.message = message


class Refusal(BaseModel):
    code: str
    message: str


def mm_to_m(mm: float) -> float:
    """Millimetres to metres without float noise, to a whole tenth of a millimetre.
    EditRefused('bad_distance') for anything finer, so a 0.1 mm edit is exact and 0.05 mm is not guessed."""
    d = Decimal(repr(float(mm)))
    if not d.is_finite() or abs(d) > Decimal(str(MAX_MOVE_MM)):
        raise EditRefused("bad_distance", f"{mm} mm is not a distance this engine accepts (limit 50 m).")
    if d * 10 != (d * 10).to_integral_value():
        raise EditRefused("bad_distance", f"{mm} mm is finer than 0.1 mm, the precision layouts are kept to.")
    return float(d / 1000)


class MoveWall(BaseModel):
    """Move one side of a room, or an external side of a floor's footprint, by a signed distance.

    distance_mm is positive away from the room (the room grows) and negative towards it.
    Give room_id for a room's side; leave it out and give floor for a side of the whole footprint."""

    op: Literal["move_wall"] = "move_wall"
    room_id: str | None = Field(default=None, max_length=60)
    floor: int | None = Field(default=None, ge=0, le=9)
    side: Side
    distance_mm: float


class ResizeRoom(BaseModel):
    """Set a room's width (along x) or depth (along y). It moves one wall: move_side if given,
    otherwise the right (width) or rear (depth) wall, then the opposite one if that is refused.
    measure 'clear' is between wall faces, as the rule checks measure; 'centreline' is the stored
    rectangle."""

    op: Literal["resize_room"] = "resize_room"
    room_id: str = Field(max_length=60)
    dimension: Literal["width", "depth"]
    size_mm: float = Field(gt=0)
    measure: Literal["clear", "centreline"] = "clear"
    move_side: Side | None = None


class SetbacksMm(BaseModel):
    front: float | None = Field(default=None, ge=0)
    rear: float | None = Field(default=None, ge=0)
    left: float | None = Field(default=None, ge=0)
    right: float | None = Field(default=None, ge=0)


class RoomArea(BaseModel):
    room_type: Literal["living", "dining", "kitchen", "bedroom", "bathroom"]
    target_area_m2: float | None = Field(ge=1, le=200)  # None goes back to the usual size


class ChangeBrief(BaseModel):
    """Change brief values and regenerate. Makes a new brief revision and new options; the option it is
    sent from is left alone. Only the fields given change."""

    op: Literal["change_brief"] = "change_brief"
    bedrooms: int | None = Field(default=None, ge=1, le=6)
    dining: bool | None = None
    floors: Literal[1, 2] | None = None
    setbacks_mm: SetbacksMm | None = None
    plot_width_mm: float | None = Field(default=None, gt=0, le=100_000)
    plot_depth_mm: float | None = Field(default=None, gt=0, le=100_000)
    room_areas: list[RoomArea] = Field(default_factory=list, max_length=5)


EditOp = Annotated[MoveWall | ResizeRoom | ChangeBrief, Field(discriminator="op")]
