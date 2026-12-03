"""Steady-state monthly heat balance of a free-running single zone (simplified ISO 13790 / ISO 52016-1).

    H_tr  = sum(U x A) over walls, windows, doors, roof, floor            [W/K]
    H_ve  = ach x V x 0.33                                                [W/K]
    Q_sol = windows: I x A x g x (1 - frame) x shading
            opaque:  U x A x alpha x I / h_e,  h_e = 1 / R_se             [W]
    Q_int = (people + appliances) W/m2 x floor area                       [W]
    T_in  = T_out + (Q_sol + Q_int) / (H_tr + H_ve)

All inputs arrive as plain floats in `Envelope`, so the arithmetic is testable by hand.
"""

from collections.abc import Mapping, Sequence
from dataclasses import dataclass

from archmind.design.thermal.schema import (
    COMPASS,
    Annual,
    Element,
    GainSource,
    MonthResult,
    Takeoff,
)


@dataclass(frozen=True)
class Envelope:
    u_wall: float
    u_window: float
    u_door: float
    u_roof: float
    u_floor: float
    alpha_wall: float
    alpha_roof: float
    r_se: float
    g_window: float
    frame_fraction: float
    shading: float
    ach: float
    air_heat_capacity: float
    gain_people_w_m2: float
    gain_appliances_w_m2: float
    days: Sequence[float]
    t_out: Sequence[float]


def heat_loss(t: Takeoff, e: Envelope) -> dict[Element, float]:
    return {
        "walls": e.u_wall * sum(t.wall_area_net_m2.values()),
        "windows": e.u_window * sum(t.window_area_m2.values()),
        "doors": e.u_door * sum(t.door_area_m2.values()),
        "roof": e.u_roof * t.roof_area_m2,
        "floor": e.u_floor * t.ground_floor_area_m2,
        "ventilation": e.ach * t.heated_volume_m3 * e.air_heat_capacity,
    }


def solve(
    t: Takeoff, e: Envelope, irr: Mapping[str, Sequence[float]]
) -> tuple[dict[Element, float], float, list[MonthResult], Annual]:
    h = heat_loss(t, e)
    h_total = sum(h.values())
    months: list[MonthResult] = []
    for m in range(12):
        gains: dict[GainSource, float] = {
            "solar_windows": sum(
                irr[c][m] * t.window_area_m2[c] * e.g_window * (1 - e.frame_fraction) * e.shading
                for c in COMPASS
            ),
            "solar_walls": sum(
                e.u_wall * t.wall_area_net_m2[c] * e.alpha_wall * irr[c][m] * e.r_se for c in COMPASS
            ),
            "solar_roof": e.u_roof * t.roof_area_m2 * e.alpha_roof * irr["H"][m] * e.r_se,
            "people": e.gain_people_w_m2 * t.floor_area_m2,
            "appliances": e.gain_appliances_w_m2 * t.floor_area_m2,
        }
        total = sum(gains.values())
        rise = total / h_total
        months.append(
            MonthResult(
                month=m + 1,
                days=int(e.days[m]),
                outdoor_c=e.t_out[m],
                indoor_c=e.t_out[m] + rise,
                rise_k=rise,
                gains_w=gains,
                gains_total_w=total,
                irradiance_w_m2={k: irr[k][m] for k in (*COMPASS, "H")},
            )
        )
    return h, h_total, months, _annual(months, h_total)


def _annual(months: list[MonthResult], h_total: float) -> Annual:
    days = sum(m.days for m in months)
    kwh: dict[GainSource, float] = dict.fromkeys(months[0].gains_w, 0.0)
    for m in months:
        for k, w in m.gains_w.items():
            kwh[k] += w * m.days * 24 / 1000
    out = sum(m.outdoor_c * m.days for m in months) / days
    ind = sum(m.indoor_c * m.days for m in months) / days
    return Annual(
        outdoor_mean_c=out,
        indoor_mean_c=ind,
        rise_mean_k=ind - out,
        indoor_max_c=max(m.indoor_c for m in months),
        indoor_min_c=min(m.indoor_c for m in months),
        gains_kwh=kwh,
        gains_total_kwh=sum(kwh.values()),
        heat_loss_kwh_per_k_year=h_total * days * 24 / 1000,
    )
