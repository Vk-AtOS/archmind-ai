"""Monthly mean irradiance on vertical surfaces from monthly mean daily horizontal irradiation.

Method (Duffie and Beckman, monthly mean day): extraterrestrial radiation H0 from latitude and declination;
clearness KT = H / H0; diffuse share Hd/H from the Erbs monthly correlation; hourly split with the
Collares-Pereira and Rabl distributions; isotropic-sky (Liu-Jordan) transposition with ground reflection.
The hourly values are integrated over the day in 5 minute steps. Nothing is rounded.
"""

import math
from functools import lru_cache

from archmind.design.thermal.schema import COMPASS

STEP_H = 1 / 12  # integration step, hours
AZIMUTH = {"N": 180.0, "E": -90.0, "S": 0.0, "W": 90.0}  # surface azimuth, south = 0, west positive
SURFACES = (*COMPASS, "H")


def _rad(d: float) -> float:
    return math.radians(d)


def _r_tot(w: float, ws: float, a: float, b: float, denom: float) -> float:
    """Collares-Pereira and Rabl: share of the day's total irradiation falling in one hour at hour angle w."""
    return (math.pi / 24) * (a + b * math.cos(w)) * (math.cos(w) - math.cos(ws)) / denom


def _r_dif(w: float, ws: float, denom: float) -> float:
    """Liu and Jordan: the same for diffuse irradiation."""
    return (math.pi / 24) * (math.cos(w) - math.cos(ws)) / denom


@lru_cache(maxsize=8)
def vertical_and_horizontal(
    lat_deg: float,
    albedo: float,
    gsc: float,
    mean_days: tuple[float, ...],
    erbs_low: tuple[float, ...],
    erbs_high: tuple[float, ...],
    h_kwh_day: tuple[float, ...],
) -> dict[str, tuple[float, ...]]:
    """Mean irradiance in W/m2 averaged over 24 h, per month, for N/E/S/W vertical and "H" horizontal."""
    out: dict[str, list[float]] = {s: [] for s in SURFACES}
    phi = _rad(lat_deg)
    for n, h_kwh in zip(mean_days, h_kwh_day, strict=True):
        delta = _rad(23.45 * math.sin(_rad(360 * (284 + n) / 365)))
        ws = math.acos(max(-1.0, min(1.0, -math.tan(phi) * math.tan(delta))))  # sunset hour angle, rad
        e0 = 1 + 0.033 * math.cos(_rad(360 * n / 365))
        h0 = (
            (24 / math.pi)
            * gsc
            * e0
            * (math.cos(phi) * math.cos(delta) * math.sin(ws) + ws * math.sin(phi) * math.sin(delta))
        )  # Wh/m2/day
        h = h_kwh * 1000.0
        kt = h / h0
        a = erbs_low if math.degrees(ws) <= 81.4 else erbs_high
        hd = h * (a[0] + a[1] * kt + a[2] * kt**2 + a[3] * kt**3)
        hd = max(0.0, min(h, hd))
        wsd = math.degrees(ws)
        a_c = 0.409 + 0.5016 * math.sin(_rad(wsd - 60))
        b_c = 0.6609 - 0.4767 * math.sin(_rad(wsd - 60))
        denom = math.sin(ws) - ws * math.cos(ws)
        totals = dict.fromkeys(SURFACES, 0.0)
        steps = int(round(2 * wsd / 15 / STEP_H))
        dt = (2 * wsd / steps) / 15  # hours per step

        hours = [-ws + (i + 0.5) * (2 * ws / steps) for i in range(steps)]  # midpoint rule over daylight
        # The published distributions integrate to about 1; rescale so the day adds up to H and Hd exactly.
        norm_t = sum(_r_tot(w, ws, a_c, b_c, denom) for w in hours) * dt
        norm_d = sum(_r_dif(w, ws, denom) for w in hours) * dt
        for w in hours:
            i_tot = max(0.0, _r_tot(w, ws, a_c, b_c, denom) / norm_t * h)
            i_dif = min(i_tot, max(0.0, _r_dif(w, ws, denom) / norm_d * hd))
            i_beam = i_tot - i_dif
            cos_z = math.cos(phi) * math.cos(delta) * math.cos(w) + math.sin(phi) * math.sin(delta)
            totals["H"] += i_tot * dt
            for s in COMPASS:
                g = _rad(AZIMUTH[s])
                cos_t = (
                    -math.sin(delta) * math.cos(phi) * math.cos(g)
                    + math.cos(delta) * math.sin(phi) * math.cos(g) * math.cos(w)
                    + math.cos(delta) * math.sin(g) * math.sin(w)
                )
                beam = i_beam * cos_t / cos_z if cos_t > 0 and cos_z > 0.01 else 0.0
                totals[s] += (beam + 0.5 * i_dif + 0.5 * albedo * i_tot) * dt
        for surface in SURFACES:
            out[surface].append(totals[surface] / 24.0)
    return {s: tuple(v) for s, v in out.items()}
