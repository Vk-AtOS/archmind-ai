"""Every assumption of the thermal model, as data: value, unit, source, and whether it was verified.

`verified=False` means a placeholder or a value recalled from memory that nobody has checked against a
source the author opened. Such a figure must never be shown as sourced. Constructions carry no U-value:
it is calculated from layers in `balance.construction_out`.
"""

from archmind.design.geometry import EXT_THICKNESS, SLAB_DEPTH
from archmind.design.thermal.schema import Figure, Source

ENS = "ens2018"
NASA = "nasa_power"
CODE = "archmind_code"
PLACEHOLDER = "placeholder"
DB = "duffie_beckman"
ACEEE = "aceee_chennai"

SOURCES: dict[str, Source] = {
    s.id: s
    for s in [
        Source(
            id=ENS,
            title="Eco-Niwas Samhita 2018 (ECBC for Residential Buildings), Part I: Building Envelope, "
            "Bureau of Energy Efficiency, Annexure 5 (Tables 6, 7), Annexure 8 (Table 17), Annexure 10",
            url="https://policy.asiapacificenergy.org/sites/default/files/"
            "Eco-Niwas%20Samhita%202018%20%28Energy%20Conservation%20Building%20Code%20for%20Residential"
            "%20Buildings%29.pdf",
            opened=True,
            note="Mirror of the BEE document. Table 7 cites ASHRAE 2009 and BIS SP 41 (1987) for its "
            "conductivities. Cross-check: CEPT/BMTPC database measured fired clay brick 0.38 to 1.12 W/mK "
            "(https://www.bmtpc.org/DataFiles/CMS/file/PDF_Files/ThermalProperitiesOfBldg_Material_Tech_v1.pdf, opened).",
        ),
        Source(
            id=NASA,
            title="NASA POWER Climatology API v2.10.2, 25-year monthly climatology Jan 2001 - Dec 2025 "
            "(MERRA2, SYN1DEG), point 12.97 N 77.59 E, parameters T2M and ALLSKY_SFC_SW_DWN",
            url="https://power.larc.nasa.gov/api/temporal/climatology/point?parameters=ALLSKY_SFC_SW_DWN,T2M"
            "&community=RE&longitude=77.59&latitude=12.97&format=json",
            opened=True,
            note="Gridded reanalysis and satellite data, not a ground station. T2M is the grid-cell mean, "
            "not an IMD observatory normal. The IMD Bengaluru climatological PDF could not be read "
            "(https://mausam.imd.gov.in/bengaluru/mcdata/Bengaluru.pdf).",
        ),
        Source(
            id=CODE,
            title="ArchMind design/geometry.py constants (the same thicknesses the quantities and drawings use)",
            url="https://github.com/Vk-AtOS/archmind-ai/blob/main/apps/api/archmind/design/geometry.py",
            opened=True,
        ),
        Source(
            id=PLACEHOLDER,
            title="No source. Placeholder chosen by the author of the model, awaiting a cited value",
            url="",
            opened=False,
        ),
        Source(
            id=DB,
            title="Duffie and Beckman, Solar Engineering of Thermal Processes (monthly mean day, Erbs "
            "diffuse-fraction correlation, Collares-Pereira and Rabl hourly distribution, Liu-Jordan tilted "
            "surface), recalled from memory",
            url="",
            opened=False,
            note="Book, not opened for this table.",
        ),
        Source(
            id=ACEEE,
            title="ACEEE Summer Study 2016, paper 3_820 (cool roof field test, Chennai): baseline concrete "
            "roof solar reflectance 0.30",
            url="https://www.aceee.org/files/proceedings/2016/data/papers/3_820.pdf",
            opened=False,
            note="Seen in a search-result snippet only; the paper was not opened.",
        ),
    ]
}


def _f(
    id: str, name: str, value: float | list[float], unit: str, source: str, verified: bool, note: str = ""
) -> Figure:
    return Figure(id=id, name=name, value=value, unit=unit, source_id=source, verified=verified, note=note)


_ENS7 = "ENS 2018 Annexure 5 Table 7"
FIGURES: dict[str, Figure] = {
    f.id: f
    for f in [
        # Conductivities
        _f("k_brick", "Solid burnt clay brick, 1760 kg/m3", 0.850, "W/mK", ENS, True, f"{_ENS7}, row 2"),
        _f("k_plaster", "Cement plaster, 1762 kg/m3", 0.721, "W/mK", ENS, True, f"{_ENS7}, row 19"),
        _f("k_rcc", "Reinforced cement concrete, 2288 kg/m3", 1.580, "W/mK", ENS, True, f"{_ENS7}, row 14"),
        _f("k_eps", "Expanded polystyrene, 24 kg/m3", 0.035, "W/mK", ENS, True, f"{_ENS7}, insulating row 2"),
        _f("k_timber", "Timber, 720 kg/m3", 0.144, "W/mK", ENS, True, f"{_ENS7}, row 25"),
        _f("k_floor_concrete", "Dense concrete, 2410 kg/m3", 1.740, "W/mK", ENS, True, f"{_ENS7}, row 13"),
        _f(
            "k_soil",
            "Ground under the slab",
            2.0,
            "W/mK",
            PLACEHOLDER,
            False,
            "Recalled as the ISO 13370 default for soil; standard not opened.",
        ),
        # Thicknesses
        _f("t_brick", "External wall masonry", EXT_THICKNESS, "m", CODE, True, "geometry.EXT_THICKNESS"),
        _f("t_plaster", "Plaster coat", 0.012, "m", PLACEHOLDER, False, "Typical 12 mm; not sourced."),
        _f("t_slab", "RCC roof slab", SLAB_DEPTH, "m", CODE, True, "geometry.SLAB_DEPTH"),
        _f("t_eps", "Roof insulation board", 0.040, "m", PLACEHOLDER, False, "What-if value, not a design."),
        _f("t_floor", "Floor concrete on ground", 0.100, "m", PLACEHOLDER, False, "Not sourced."),
        _f(
            "t_soil",
            "Ground layer counted under the floor",
            1.0,
            "m",
            PLACEHOLDER,
            False,
            "Crude stand-in for ISO 13370 ground coupling.",
        ),
        _f("t_door", "Timber door leaf", 0.035, "m", PLACEHOLDER, False, "Not sourced."),
        # Surface resistances
        _f("r_si_wall", "Interior surface resistance, wall", 0.13, "m2K/W", ENS, True, "ENS Table 6"),
        _f(
            "r_si_roof",
            "Interior surface resistance, roof",
            0.17,
            "m2K/W",
            ENS,
            True,
            "ENS Table 6, composite/hot-dry/warm-humid/temperate climate",
        ),
        _f(
            "r_si_floor",
            "Interior surface resistance, floor",
            0.17,
            "m2K/W",
            ENS,
            False,
            "Downward-flow value. ENS gives 0.17 for roofs only; use for floors not confirmed in an opened source.",
        ),
        _f(
            "r_se",
            "Exterior surface resistance",
            0.04,
            "m2K/W",
            ENS,
            True,
            "ENS Table 6. Its inverse (25 W/m2K) is the external coefficient used for solar absorbed by opaque surfaces.",
        ),
        # Glazing
        _f(
            "u_window",
            "Single clear glass window U-value",
            5.80,
            "W/m2K",
            ENS,
            True,
            "ENS Annexure 8 Table 17: the glass of the worked example, quoted as a typical single clear glass.",
        ),
        _f("g_window", "Single clear glass SHGC", 0.80, "-", ENS, True, "Same table, VLT 85%."),
        _f(
            "frame_fraction",
            "Window frame share of area",
            0.20,
            "-",
            PLACEHOLDER,
            False,
            "Recalled from ISO 13790 as seen in third-party code; not read in the standard.",
        ),
        _f(
            "shading_factor",
            "Shading and curtain factor on window solar gain",
            0.80,
            "-",
            PLACEHOLDER,
            False,
            "No overhangs are modelled; this is a single guess.",
        ),
        # Opaque solar
        _f("alpha_wall", "Solar absorptance, plastered wall", 0.50, "-", PLACEHOLDER, False),
        _f(
            "alpha_roof_bare",
            "Solar absorptance, bare weathered concrete roof",
            0.70,
            "-",
            ACEEE,
            False,
            "1 - 0.30 reflectance from a snippet; not opened.",
        ),
        _f(
            "alpha_roof_cool",
            "Solar absorptance, cool-roof finish",
            0.40,
            "-",
            ENS,
            True,
            "1 - 0.6: ECBC 2017 minimum initial solar reflectance for a cool roof, quoted in ENS Annexure 10. "
            "A minimum, so a finish that just complies; absorptance = 1 - reflectance.",
        ),
        # Ventilation and gains
        _f(
            "ach",
            "Air change rate incl. infiltration",
            2.0,
            "1/h",
            PLACEHOLDER,
            False,
            "Free-running with windows partly open. Very uncertain; the result is sensitive to it.",
        ),
        _f(
            "air_heat_capacity",
            "Volumetric heat capacity of air (rho x c / 3600)",
            0.33,
            "Wh/m3K",
            PLACEHOLDER,
            False,
            "1.2 kg/m3 x 1005 J/kgK / 3600 is 0.335; the brief asks for 0.33.",
        ),
        _f("gain_people", "Internal gain, people (24 h mean)", 1.5, "W/m2 floor", PLACEHOLDER, False),
        _f(
            "gain_appliances",
            "Internal gain, appliances and lighting (24 h mean)",
            2.5,
            "W/m2 floor",
            PLACEHOLDER,
            False,
        ),
        # Solar geometry and climate
        _f(
            "latitude",
            "Latitude of Bengaluru point",
            12.97,
            "deg N",
            NASA,
            True,
            "Query point of the climate table.",
        ),
        _f("albedo", "Ground reflectance", 0.20, "-", DB, False, "Textbook default, not opened."),
        _f("solar_constant", "Solar constant", 1367.0, "W/m2", DB, False),
        _f(
            "mean_day",
            "Day of year used for each month (monthly mean day)",
            [17.0, 47, 75, 105, 135, 162, 198, 228, 258, 288, 318, 344],
            "day",
            DB,
            False,
        ),
        _f(
            "days_in_month",
            "Days in month (non-leap year)",
            [31.0, 28, 31, 30, 31, 30, 31, 31, 30, 31, 30, 31],
            "day",
            PLACEHOLDER,
            False,
            "Calendar fact; no source needed, listed so every number is.",
        ),
        _f(
            "erbs_low",
            "Diffuse fraction, sunset angle <= 81.4 deg (a0..a3)",
            [1.391, -3.560, 4.189, -2.137],
            "-",
            DB,
            False,
            "Erbs et al. monthly correlation, recalled.",
        ),
        _f(
            "erbs_high",
            "Diffuse fraction, sunset angle > 81.4 deg (a0..a3)",
            [1.311, -3.022, 3.427, -1.821],
            "-",
            DB,
            False,
            "Erbs et al. monthly correlation, recalled.",
        ),
        _f(
            "t_outdoor",
            "Monthly mean 2 m air temperature, Jan-Dec",
            [21.1, 23.52, 26.75, 28.37, 26.97, 24.28, 23.54, 23.31, 23.15, 22.54, 21.14, 20.22],
            "degC",
            NASA,
            True,
            "T2M",
        ),
        _f(
            "h_horizontal",
            "Monthly mean daily global horizontal irradiation, Jan-Dec",
            [5.4953, 6.2806, 6.607, 6.5966, 6.222, 5.328, 4.7582, 4.8199, 5.2908, 5.0251, 4.6637, 4.7525],
            "kWh/m2/day",
            NASA,
            True,
            "ALLSKY_SFC_SW_DWN. Gridded all-sky product, likely a little high against ground stations.",
        ),
    ]
}


class ConstructionSpec:
    """A construction as data: layers are (name, thickness figure id, conductivity figure id), outside first."""

    def __init__(
        self,
        id: str,
        name: str,
        kind: str,
        layers: list[tuple[str, str, str]],
        r_si: str,
        absorptance: str | None = None,
    ) -> None:
        self.id, self.name, self.kind, self.layers, self.r_si, self.absorptance = (
            id,
            name,
            kind,
            layers,
            r_si,
            absorptance,
        )


_PLASTER = ("Cement plaster", "t_plaster", "k_plaster")
CONSTRUCTIONS: dict[str, ConstructionSpec] = {
    c.id: c
    for c in [
        ConstructionSpec(
            "wall_brick_230",
            "230 mm burnt brick wall, cement plaster both sides",
            "wall",
            [_PLASTER, ("Burnt clay brick", "t_brick", "k_brick"), _PLASTER],
            "r_si_wall",
            "alpha_wall",
        ),
        ConstructionSpec(
            "roof_rcc_bare",
            "150 mm RCC slab, plaster below, bare weathered top",
            "roof",
            [("RCC slab", "t_slab", "k_rcc"), _PLASTER],
            "r_si_roof",
            "alpha_roof_bare",
        ),
        ConstructionSpec(
            "roof_rcc_insulated",
            "150 mm RCC slab, 40 mm EPS on top, plaster below",
            "roof",
            [("EPS insulation", "t_eps", "k_eps"), ("RCC slab", "t_slab", "k_rcc"), _PLASTER],
            "r_si_roof",
            "alpha_roof_bare",
        ),
        ConstructionSpec(
            "roof_rcc_cool",
            "150 mm RCC slab, plaster below, cool-roof finish",
            "roof",
            [("RCC slab", "t_slab", "k_rcc"), _PLASTER],
            "r_si_roof",
            "alpha_roof_cool",
        ),
        ConstructionSpec(
            "floor_concrete_ground",
            "Concrete floor on ground (with a 1 m soil layer standing in for ground coupling)",
            "floor",
            [("Concrete", "t_floor", "k_floor_concrete"), ("Soil", "t_soil", "k_soil")],
            "r_si_floor",
        ),
        ConstructionSpec(
            "door_timber",
            "Timber external door",
            "door",
            [("Timber", "t_door", "k_timber")],
            "r_si_wall",
        ),
    ]
}
WINDOW_ID = "window_single_clear"  # U-value is a tabulated figure (u_window), not built from layers
ROOF_OPTIONS = ("roof_rcc_bare", "roof_rcc_insulated", "roof_rcc_cool")

SIMPLIFICATIONS = [
    "Steady state, one month at a time: no thermal mass, no utilisation factor, no day-night swing. A heavy "
    "RCC and brick house really is warmer at night and cooler by day than this monthly mean.",
    "Free-running: no heating, cooling or fans. No night ventilation or occupant behaviour; one fixed air change rate.",
    "Single zone: the whole house is one well-mixed air volume, every floor at the same temperature.",
    "No adjacent buildings, trees or overhangs: shading is one flat factor on window gain.",
    "The ground is at the outdoor monthly mean temperature, with a crude 1 m soil layer for the floor. "
    "Real ground temperature lags and has a smaller range.",
    "Solar on opaque walls and roof uses absorbed radiation x U / external coefficient. Long-wave loss to the "
    "sky is left out, which overstates roof gain somewhat.",
    "Window solar gain uses the glass SHGC at normal incidence with no angle correction. Doors get no solar gain.",
    "Monthly irradiation on vertical surfaces is computed from monthly mean daily horizontal irradiation with an "
    "isotropic-sky model on a mean day. It ignores cloud-pattern differences between morning and afternoon.",
    "Climate is gridded NASA POWER data for one point, not an observed typical year for the plot.",
    "Wall areas are centreline lengths x storey height less windows and external doors. Parapets, beams, "
    "columns and thermal bridges are not modelled. Interior walls and slabs between floors are ignored.",
    "External doors counted are the entrance and terrace doors only. Doors from rooms to the corridor are internal.",
]
