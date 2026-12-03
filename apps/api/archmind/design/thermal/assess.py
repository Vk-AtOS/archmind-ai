"""assess() and compare(): the public entry points of the thermal model."""

from typing import Any

from archmind.design.brief import DesignBrief
from archmind.design.layout import LayoutOption
from archmind.design.thermal import balance
from archmind.design.thermal.data import (
    CONSTRUCTIONS,
    FIGURES,
    ROOF_OPTIONS,
    SIMPLIFICATIONS,
    SOURCES,
)
from archmind.design.thermal.schema import (
    AssumptionOut,
    ConstructionOut,
    Figure,
    Layer,
    ThermalDelta,
    ThermalResult,
)
from archmind.design.thermal.solar import vertical_and_horizontal
from archmind.design.thermal.takeoff import DEFAULT_FRONT_FACES, orientation, take_off

MODEL_VERSION = "0.1.0"
LABEL = "Indicative estimate from a simplified steady-state model; not a comfort, energy or code assessment."
_NOT_COMPARED = {"assumptions", "sources", "simplifications", "unverified_figures", "label", "model_version"}


class Ledger:
    """Hands out figure values and remembers which ones were used, so the assumptions list is complete
    by construction."""

    def __init__(self) -> None:
        self.used: dict[str, Figure] = {}

    def fig(self, id: str) -> Figure:
        f = FIGURES[id]
        self.used[id] = f
        return f

    def v(self, id: str) -> float:
        value = self.fig(id).value
        assert isinstance(value, float)
        return value

    def series(self, id: str) -> tuple[float, ...]:
        value = self.fig(id).value
        assert isinstance(value, list)
        return tuple(value)


def _construction(ledger: Ledger, cid: str) -> ConstructionOut:
    spec = CONSTRUCTIONS[cid]
    layers = [
        Layer(
            name=n,
            thickness_m=ledger.v(t),
            conductivity_w_mk=ledger.v(k),
            thickness_figure=t,
            conductivity_figure=k,
        )
        for n, t, k in spec.layers
    ]
    r_si, r_se = ledger.v(spec.r_si), ledger.v("r_se")
    r_total = r_si + r_se + sum(layer.thickness_m / layer.conductivity_w_mk for layer in layers)
    return ConstructionOut(
        id=cid,
        name=spec.name,
        kind=spec.kind,  # type: ignore[arg-type]
        layers=layers,
        r_si=r_si,
        r_se=r_se,
        r_total_m2k_w=r_total,
        u_w_m2k=1 / r_total,
        solar_absorptance=ledger.v(spec.absorptance) if spec.absorptance else None,
    )


def assess(
    layout: LayoutOption,
    brief: DesignBrief,
    front_faces: str = DEFAULT_FRONT_FACES,
    *,
    roof: str = "roof_rcc_bare",
    orientation_given: bool = False,
) -> ThermalResult:
    """Indicative monthly indoor temperature of the house. `brief` is accepted so callers can later pass
    brief-level inputs; today it has none the model uses (no orientation, no occupancy). Pass
    `orientation_given=True` when `front_faces` is the user's statement, not the default."""
    if roof not in ROOF_OPTIONS:
        raise ValueError(f"roof must be one of {', '.join(ROOF_OPTIONS)}, not {roof!r}")
    ledger = Ledger()
    orient = orientation(front_faces, orientation_given)
    takeoff = take_off(layout, front_faces)
    cons = [
        _construction(ledger, c) for c in ("wall_brick_230", roof, "floor_concrete_ground", "door_timber")
    ]
    by_kind = {c.kind: c for c in cons}
    u_window = ledger.v("u_window")
    window = ConstructionOut(
        id="window_single_clear",
        name="Single clear glazing",
        kind="window",
        layers=[],
        r_si=0.0,
        r_se=0.0,
        r_total_m2k_w=1 / u_window,
        u_w_m2k=u_window,
    )
    env = balance.Envelope(
        u_wall=by_kind["wall"].u_w_m2k,
        u_window=u_window,
        u_door=by_kind["door"].u_w_m2k,
        u_roof=by_kind["roof"].u_w_m2k,
        u_floor=by_kind["floor"].u_w_m2k,
        alpha_wall=ledger.v("alpha_wall"),
        alpha_roof=by_kind["roof"].solar_absorptance or 0.0,
        r_se=ledger.v("r_se"),
        g_window=ledger.v("g_window"),
        frame_fraction=ledger.v("frame_fraction"),
        shading=ledger.v("shading_factor"),
        ach=ledger.v("ach"),
        air_heat_capacity=ledger.v("air_heat_capacity"),
        gain_people_w_m2=ledger.v("gain_people"),
        gain_appliances_w_m2=ledger.v("gain_appliances"),
        days=ledger.series("days_in_month"),
        t_out=ledger.series("t_outdoor"),
    )
    irr = vertical_and_horizontal(
        ledger.v("latitude"),
        ledger.v("albedo"),
        ledger.v("solar_constant"),
        ledger.series("mean_day"),
        ledger.series("erbs_low"),
        ledger.series("erbs_high"),
        ledger.series("h_horizontal"),
    )
    h, h_total, months, annual = balance.solve(takeoff, env, irr)
    used = sorted(ledger.used.values(), key=lambda f: f.id)
    sources = sorted({f.source_id for f in used})
    return ThermalResult(
        model_version=MODEL_VERSION,
        label=LABEL,
        orientation=orient,
        takeoff=takeoff,
        roof_option=roof,
        constructions=[*cons, window],
        heat_loss_w_k=h,
        heat_loss_total_w_k=h_total,
        months=months,
        annual=annual,
        simplifications=SIMPLIFICATIONS,
        assumptions=[AssumptionOut(figure=f, source=SOURCES[f.source_id]) for f in used],
        sources=[SOURCES[s] for s in sources],
        unverified_figures=[f.id for f in used if not f.verified],
    )


def _flat(prefix: str, x: Any, out: dict[str, float]) -> None:
    if isinstance(x, bool):
        return
    if isinstance(x, int | float):
        out[prefix] = float(x)
    elif isinstance(x, dict):
        for k, v in x.items():
            _flat(f"{prefix}.{k}" if prefix else str(k), v, out)
    elif isinstance(x, list):
        for i, v in enumerate(x):
            _flat(f"{prefix}[{i}]", v, out)


def compare(a: ThermalResult, b: ThermalResult) -> ThermalDelta:
    """b - a for every numeric output present in both, with no rounding. A positive annual indoor mean
    means option b is warmer."""
    fa: dict[str, float] = {}
    fb: dict[str, float] = {}
    _flat("", a.model_dump(exclude=_NOT_COMPARED), fa)
    _flat("", b.model_dump(exclude=_NOT_COMPARED), fb)
    return ThermalDelta(
        a_orientation=a.orientation.front_faces,
        b_orientation=b.orientation.front_faces,
        values={k: fb[k] - fa[k] for k in fa if k in fb},
        annual_indoor_mean_c=b.annual.indoor_mean_c - a.annual.indoor_mean_c,
        heat_loss_total_w_k=b.heat_loss_total_w_k - a.heat_loss_total_w_k,
    )
