"""Rule packs (ARCH-147): versioned, city-scoped rule data. Values are data, never code."""

import json
from functools import cache
from pathlib import Path
from typing import Literal

from pydantic import BaseModel

PACK_DIR = Path(__file__).parent / "rulepacks"


class Rule(BaseModel):
    id: str
    value: float
    unit: str
    status: Literal["provisional", "verified", "internal"]  # internal = our design default, not a bylaw
    source: str
    basis: Literal["absolute", "plot_depth", "plot_width"] = "absolute"  # else value is a share of it
    plot_over_m2: float = 0  # exclusive
    plot_upto_m2: float | None = None  # inclusive; None = no upper bound


class RulePack(BaseModel):
    id: str
    version: str
    jurisdiction: str
    units: Literal["m"]
    status_note: str = ""
    rules: list[Rule]

    def for_plot(self, width: float, depth: float) -> "RulePack":
        """Only the rules that cover this plot, with shares of its width or depth turned into metres.
        A plot size no rule covers is left out, so its check reports unknown."""
        area = round(width * depth, 6)  # 12.5 x 20 must land on 250, not just above it
        size = {"plot_depth": depth, "plot_width": width, "absolute": 1.0}
        rules = [
            r.model_copy(update={"value": r.value * size[r.basis], "basis": "absolute"})
            for r in self.rules
            if area > r.plot_over_m2 and (r.plot_upto_m2 is None or area <= r.plot_upto_m2)
        ]
        return self.model_copy(update={"rules": rules})

    def get(self, rule_id: str) -> Rule | None:
        return next((r for r in self.rules if r.id == rule_id), None)

    def value(self, rule_id: str, default: float) -> float:
        r = self.get(rule_id)
        return r.value if r else default


def list_packs() -> list[RulePack]:
    return [load_pack(p.stem) for p in sorted(PACK_DIR.glob("*.json"))]


@cache
def load_pack(pack_id: str) -> RulePack:
    if not pack_id.replace("-", "").replace(".", "").isalnum():
        raise ValueError(f"invalid rule pack id: {pack_id!r}")
    path = PACK_DIR / f"{pack_id}.json"
    if not path.is_file():
        raise ValueError(f"unknown rule pack: {pack_id}")
    return RulePack.model_validate(json.loads(path.read_text()))
