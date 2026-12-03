"""Indicative indoor temperature model (ARCH-199). Import `assess` and `compare` from here.

Deterministic code only: no AI model is called. See docs/thermal-model.md for the method and its limits.
"""

from archmind.design.thermal.assess import assess, compare
from archmind.design.thermal.schema import ThermalDelta, ThermalResult
from archmind.design.thermal.takeoff import DEFAULT_FRONT_FACES

__all__ = ["DEFAULT_FRONT_FACES", "ThermalDelta", "ThermalResult", "assess", "compare"]
