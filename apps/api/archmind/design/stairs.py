"""Stair sizes from the step rules (ARCH-171). One source for the generator and the checks.

Stairs are two equal flights side by side that turn at a half landing. Clear sizes, in metres.
"""

import math

from pydantic import BaseModel

from archmind.design.geometry import STOREY_HEIGHT
from archmind.design.rules import RulePack


class StairSize(BaseModel):
    risers_per_flight: int
    width: float  # both flights
    length: float  # the treads of one flight plus the landing


def stair_size(pack: RulePack) -> StairSize:
    """Defaults only size the drawing when a pack has no rule. The checks then report unknown."""
    flight = pack.value("stair.width.min", 1.0)
    risers = math.ceil(STOREY_HEIGHT / pack.value("stair.riser.max", 0.19) - 1e-9)
    per_flight = math.ceil(risers / 2)
    treads = (per_flight - 1) * pack.value("stair.tread.min", 0.25)  # the last riser lands on the landing
    return StairSize(
        risers_per_flight=per_flight, width=round(2 * flight, 3), length=round(treads + flight, 3)
    )
