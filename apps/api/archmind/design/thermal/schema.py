"""Pydantic types of the indicative thermal model (ARCH-199). SI units, no rounding anywhere."""

from typing import Literal

from pydantic import BaseModel, Field

Compass = Literal["N", "E", "S", "W"]
COMPASS: tuple[Compass, ...] = ("N", "E", "S", "W")
Element = Literal["walls", "windows", "doors", "roof", "floor", "ventilation"]
GainSource = Literal["solar_windows", "solar_walls", "solar_roof", "people", "appliances"]


class Source(BaseModel):
    id: str
    title: str
    url: str  # empty when the source is a book or a standard with no free page
    opened: bool  # True only if the author of this table read the source itself (not a search snippet)
    note: str = ""


class Figure(BaseModel):
    """One number (or one series) the model uses, with where it came from."""

    id: str
    name: str
    value: float | list[float]
    unit: str
    source_id: str
    verified: bool  # False = placeholder or recalled from memory: never to be presented as sourced
    note: str = ""


class AssumptionOut(BaseModel):
    figure: Figure
    source: Source


class Layer(BaseModel):
    name: str
    thickness_m: float
    conductivity_w_mk: float
    thickness_figure: str
    conductivity_figure: str


class ConstructionOut(BaseModel):
    id: str
    name: str
    kind: Literal["wall", "roof", "floor", "door", "window"]
    layers: list[Layer]
    r_si: float
    r_se: float
    r_total_m2k_w: float
    u_w_m2k: float  # calculated: 1 / (Rsi + sum(t / k) + Rse)
    solar_absorptance: float | None = None


class Orientation(BaseModel):
    front_faces: Compass
    assumed: bool  # True when the brief has no orientation and the caller did not state one
    note: str
    facing: dict[str, Compass]  # front / rear / left / right of the plan -> compass side


class Takeoff(BaseModel):
    """Geometry in SI units. Areas in m2, volume in m3, by compass side where it matters."""

    wall_area_net_m2: dict[Compass, float]
    wall_area_gross_m2: dict[Compass, float]
    window_area_m2: dict[Compass, float]
    door_area_m2: dict[Compass, float]
    roof_area_m2: float
    ground_floor_area_m2: float
    floor_area_m2: float  # heated floor area, all floors, between inner wall faces
    heated_volume_m3: float
    storey_height_m: float


class MonthResult(BaseModel):
    month: int  # 1..12
    days: int
    outdoor_c: float
    indoor_c: float
    rise_k: float  # indoor - outdoor
    gains_w: dict[GainSource, float]
    gains_total_w: float
    irradiance_w_m2: dict[str, float]  # mean over 24 h, N/E/S/W vertical and "H" horizontal


class Annual(BaseModel):
    outdoor_mean_c: float
    indoor_mean_c: float
    rise_mean_k: float
    indoor_max_c: float
    indoor_min_c: float
    gains_kwh: dict[GainSource, float]
    gains_total_kwh: float
    heat_loss_kwh_per_k_year: float  # H_total x 8760 h / 1000 (energy exchanged per kelvin of difference)


class ThermalResult(BaseModel):
    model_version: str
    label: str
    orientation: Orientation
    takeoff: Takeoff
    roof_option: str
    constructions: list[ConstructionOut]
    heat_loss_w_k: dict[Element, float]  # U x A per element; ventilation = ach x V x 0.33
    heat_loss_total_w_k: float
    months: list[MonthResult]
    annual: Annual
    simplifications: list[str]
    assumptions: list[AssumptionOut]
    sources: list[Source]
    unverified_figures: list[str]  # ids of figures with verified = False


class ThermalDelta(BaseModel):
    """b - a for every numeric output, at full float precision, keyed by path ("annual.indoor_mean_c")."""

    a_orientation: str
    b_orientation: str
    values: dict[str, float] = Field(default_factory=dict)
    annual_indoor_mean_c: float
    heat_loss_total_w_k: float
