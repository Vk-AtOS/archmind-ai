"""Typed results of the assistant's tools and of a reply (ARCH-201). Plain data: no database objects, no
layouts, no project names or locations, so the same JSON can be shown in the web app and sent to a model."""

from typing import Literal

from pydantic import BaseModel, Field

from archmind.design.edits import EditOp
from archmind.design.edits.ops import Refusal

UNVERIFIED_MARKER = "Summary, not checked by a professional"


class RoomInfo(BaseModel):
    id: str
    name: str
    type: str
    floor: int
    width_m: float  # stored rectangle, wall centreline to centreline
    depth_m: float
    clear_width_m: float  # between wall faces, as the rule checks measure
    clear_depth_m: float
    clear_area_m2: float
    external_sides: list[str]  # sides (front, rear, left, right) on the outside of the house


class FailedCheck(BaseModel):
    rule_id: str
    subject: str
    measured: float | None = None
    limit: float | None = None
    unit: str = ""


class DesignDescription(BaseModel):
    option_label: str
    floors: int
    bedrooms: int
    rooms: list[RoomInfo]
    checks_summary: str  # worded by archmind.design.summary
    failed_checks: list[FailedCheck]
    unknown_checks: int
    rule_pack_status: str
    revision_of: str | None = None


class TemperatureDifference(BaseModel):
    """Indoor temperature change between two layouts, from the thermal model only."""

    annual_mean_k: float  # full float precision, after minus before; positive = warmer
    display: str  # never "0" for a non-zero difference
    direction: Literal["warmer", "cooler", "no change"]
    hottest_month_k: float
    heat_loss_w_k: float
    before_c: float
    after_c: float
    orientation_assumed: bool
    orientation_note: str
    caveat: str  # the model's own label
    unverified_figures: int


class RoomChangeOut(BaseModel):
    room_id: str
    name: str
    floor: int
    status: str  # changed | added | removed
    before: str  # "3.20 m x 4.10 m (13.12 m2)" clear sizes, or ""
    after: str


class CheckLine(BaseModel):
    rule_id: str
    subject: str
    measured_after: float | None = None
    limit: float | None = None
    unit: str = ""
    provisional: bool = True


class ChecksOut(BaseModel):
    newly_failing: list[CheckLine]
    newly_resolved: list[CheckLine]
    unchanged_count: int
    summary_before: str  # worded by archmind.design.summary
    summary_after: str


class CostOut(BaseModel):
    currency: str
    total_before: float
    total_after: float
    delta: float
    label: str


class QuantityOut(BaseModel):
    description: str
    unit: str
    before: float
    after: float
    delta: float


class Alternative(BaseModel):
    """One option a change of brief would generate."""

    label: str
    rooms: int
    floors: int
    checks: ChecksOut
    cost: CostOut
    temperature: TemperatureDifference | None = None


class EditProposal(BaseModel):
    """What an edit WOULD do. Nothing here is saved; applying goes through POST /options/{id}/edits."""

    ok: bool
    refused: Refusal | None = None  # an edit the engine refuses is a result, not an error
    op: EditOp | None = None
    kind: Literal["revision", "regeneration"] | None = None
    summary: str = ""  # the change in plain words
    notes: list[str] = Field(default_factory=list)  # what else moved, from the engine
    rooms: list[RoomChangeOut] = Field(default_factory=list)
    checks: ChecksOut | None = None
    cost: CostOut | None = None
    quantities: list[QuantityOut] = Field(default_factory=list)
    temperature: TemperatureDifference | None = None
    alternatives: list[Alternative] = Field(default_factory=list)


class Citation(BaseModel):
    passage_id: str
    heading: str
    text: str  # the card's passage
    source_id: str
    title: str
    publisher: str
    source_url: str
    source_date: str
    licence: str
    jurisdiction: str
    kind: str
    status: str
    source_opened: bool
    marker: str = UNVERIFIED_MARKER


class KnowledgeAnswer(BaseModel):
    query: str
    count: int
    citations: list[Citation]
    note: str = ""  # set when nothing was found


class Assumption(BaseModel):
    id: str
    name: str
    value: float | list[float]
    unit: str
    source_title: str
    verified: bool


class TemperatureExplanation(BaseModel):
    model_version: str
    label: str
    orientation_assumed: bool
    orientation_note: str
    outdoor_mean_c: float
    indoor_mean_c: float
    indoor_max_c: float
    indoor_min_c: float
    heat_loss_w_k: dict[str, float]
    heat_loss_total_w_k: float
    simplifications: list[str]
    assumptions: list[Assumption]
    unverified_figures: list[str]


class WhatChanged(BaseModel):
    has_parent: bool
    parent_label: str = ""
    rooms: list[RoomChangeOut] = Field(default_factory=list)
    checks: ChecksOut | None = None
    cost: CostOut | None = None
    temperature: TemperatureDifference | None = None


class Reply(BaseModel):
    """What a provider returns for one user message."""

    text: str
    proposal: EditProposal | None = None
    citations: list[Citation] = Field(default_factory=list)
