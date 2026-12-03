# Indicative indoor temperature model (ARCH-199)

Code: `apps/api/archmind/design/thermal/` (package), endpoint `GET /api/v1/options/{option_id}/thermal`, card
"Indoor temperature (indicative)" on the option page. Deterministic arithmetic only: no AI model is called, nothing
is rounded inside the model (rounding happens in the display), and the same option gives the same numbers.

Its purpose is to show what a small design change, such as moving a wall by 1 mm, does to the temperature inside,
computed from the geometry. It is not a prediction of how a real house feels.

## What it must not be used for

- Not a comfort assessment, not an energy assessment, not a code or bye-law compliance check, not a design sign-off.
  Never describe a design as compliant, approved or comfortable because of this number.
- Not a basis for sizing cooling, choosing insulation, or any purchase. The absolute temperatures depend on figures
  that are placeholders (listed below). The differences between options are more meaningful than the levels, and
  even they depend on the same placeholders.
- Not an hourly or peak-temperature tool: it gives monthly means of a free-running house.

## Method

A steady-state monthly heat balance for one free-running (no heating or cooling) zone, in the spirit of ISO 13790 and
ISO 52016-1 but simplified (see Simplifications). Per month:

```
H_tr  = sum over elements of U x A          walls (net of openings), windows, external doors, roof, floor   [W/K]
H_ve  = ach x V x 0.33                       ventilation and infiltration, V = heated volume                  [W/K]
H     = H_tr + H_ve
Q_win = sum_o I_o x A_win,o x g x (1 - frame) x shading                                                       [W]
Q_op  = U x A x alpha x I / h_e              walls (per orientation) and roof, h_e = 1 / R_se = 25 W/m2K      [W]
Q_int = (people + appliances) W/m2 x heated floor area                                                        [W]
T_in  = T_out + (Q_win + Q_op + Q_int) / H
```

`U = 1 / (R_si + sum(t_i / k_i) + R_se)` is calculated from layer thicknesses and conductivities (ISO 6946 style, no
thermal bridging). The window U-value is the tabulated figure of the glass, not built from layers. The floor sees the
outdoor monthly mean temperature through a 1 m soil layer.

### Geometry take-off (`takeoff.py`)

- External wall length per side comes from the floor footprint (wall centreline), not from `walls()`: `walls()` snaps
  wall ends to a 1 cm grid, which would hide a 1 mm change. A test checks that both agree to 2 cm.
- Wall area = length x `STOREY_HEIGHT` (3.0 m, `design/geometry.py`, the value the quantity engine uses) less windows
  and external doors on that side. Windows come from `openings()` (width x `WINDOW_H`); external doors are the
  entrance and terrace doors. Doors from rooms to the corridor are internal and not counted.
- Roof area = outer area of each floor minus the part covered by the floor above (terraces are roof).
- Ground floor area, heated floor area and heated volume use the footprint less one external wall thickness
  (`EXT_THICKNESS`), i.e. between inner wall faces.
- Compass: the brief has no plot orientation. The model takes `front_faces` (N, E, S or W), default **S**, and the
  result says `orientation.assumed = true` unless the caller states it. The plan has the road at the bottom and x to
  the right, so with the front facing S the left side faces W and the right side E.

### Irradiation on vertical surfaces (`solar.py`)

Method of Duffie and Beckman, monthly mean day: extraterrestrial radiation from latitude and declination; clearness
index KT = H / H0; diffuse share from the Erbs monthly correlation; hourly distribution of total and diffuse
radiation from Collares-Pereira and Rabl and Liu and Jordan (rescaled so the day adds up exactly to the input);
isotropic-sky transposition onto a vertical plane with ground reflectance 0.2. Beam on the surface is
`I_b cos(theta) / cos(theta_z)`. Integrated in 5-minute steps. A test checks that horizontal irradiation is conserved.
These formulas and coefficients were written from memory of the textbook and not checked against it: the figures are
marked unverified in the table below.

## Simplifications (also returned by the API)

- Steady state, one month at a time: no thermal mass, no utilisation factor, no day-night swing. A heavy RCC and brick
  house is in reality warmer at night and cooler by day than this monthly mean.
- Free-running with one fixed air change rate: no night ventilation, no occupant behaviour, no fans.
- Single zone: all floors one air volume at one temperature.
- No adjacent buildings, trees or overhangs: shading is one flat factor on window gain.
- The ground is at the outdoor monthly mean temperature, with a crude 1 m soil layer for the floor.
- Solar on opaque walls and roof is absorbed radiation x U / h_e. Long-wave loss to the sky is left out, which
  overstates roof gain somewhat.
- Window gain uses the glass SHGC at normal incidence with no angle correction. Doors get no solar gain.
- Isotropic sky model on a mean day. Climate is gridded NASA POWER data for one point, not an observed typical year.
- Centreline wall areas, no parapets, beams, columns or thermal bridges; interior walls and slabs ignored.

## Climate

Bengaluru only. Monthly mean 2 m air temperature and monthly mean daily global horizontal irradiation come from the
NASA POWER climatology API (MERRA2 and SYN1DEG, 2001-2025) at 12.97 N, 77.59 E; the call was made and its values
copied on 3 Dec 2026. It is gridded model and satellite data, not an India Meteorological Department station normal.
The IMD Bengaluru climatological PDF was found but could not be read, so no IMD figure is used.

## Assumptions and sources

Every number the model uses is a record in `design/thermal/data.py` with value, unit, source and a `verified` flag.
The API returns exactly the records used for the request, each with its source (title, URL, whether the author opened
it). `verified = no` means a placeholder or a value recalled from memory: it must never be shown as sourced. The web
card marks those "unverified".

Conductivities, surface resistances, glass properties and the cool-roof reflectance were read in the opened copy of
Eco-Niwas Samhita 2018 Part I (BEE), Annexure 5 Tables 6 and 7, Annexure 8 Table 17 and Annexure 10. Its Table 7
itself cites ASHRAE 2009 and BIS SP 41 (1987). The CEPT/BMTPC measured database (opened) gives 0.38 to 1.12 W/mK for
solid fired clay brick, so the table value 0.85 is inside the measured range. The glass figures (U 5.80, SHGC 0.80)
are those of the worked example in the ENS, used here as typical single clear glass.

| Figure | Value | Unit | Source | Verified |
|---|---|---|---|---|
| `k_brick`: Solid burnt clay brick, 1760 kg/m3 | 0.85 | W/mK | ens2018 | yes |
| `k_plaster`: Cement plaster, 1762 kg/m3 | 0.721 | W/mK | ens2018 | yes |
| `k_rcc`: Reinforced cement concrete, 2288 kg/m3 | 1.58 | W/mK | ens2018 | yes |
| `k_eps`: Expanded polystyrene, 24 kg/m3 | 0.035 | W/mK | ens2018 | yes |
| `k_timber`: Timber, 720 kg/m3 | 0.144 | W/mK | ens2018 | yes |
| `k_floor_concrete`: Dense concrete, 2410 kg/m3 | 1.74 | W/mK | ens2018 | yes |
| `k_soil`: Ground under the slab | 2.0 | W/mK | placeholder | **no** |
| `t_brick`: External wall masonry | 0.23 | m | archmind_code | yes |
| `t_plaster`: Plaster coat | 0.012 | m | placeholder | **no** |
| `t_slab`: RCC roof slab | 0.15 | m | archmind_code | yes |
| `t_eps`: Roof insulation board | 0.04 | m | placeholder | **no** |
| `t_floor`: Floor concrete on ground | 0.1 | m | placeholder | **no** |
| `t_soil`: Ground layer counted under the floor | 1.0 | m | placeholder | **no** |
| `t_door`: Timber door leaf | 0.035 | m | placeholder | **no** |
| `r_si_wall`: Interior surface resistance, wall | 0.13 | m2K/W | ens2018 | yes |
| `r_si_roof`: Interior surface resistance, roof | 0.17 | m2K/W | ens2018 | yes |
| `r_si_floor`: Interior surface resistance, floor | 0.17 | m2K/W | ens2018 | **no** |
| `r_se`: Exterior surface resistance | 0.04 | m2K/W | ens2018 | yes |
| `u_window`: Single clear glass window U-value | 5.8 | W/m2K | ens2018 | yes |
| `g_window`: Single clear glass SHGC | 0.8 | - | ens2018 | yes |
| `frame_fraction`: Window frame share of area | 0.2 | - | placeholder | **no** |
| `shading_factor`: Shading and curtain factor on window solar gain | 0.8 | - | placeholder | **no** |
| `alpha_wall`: Solar absorptance, plastered wall | 0.5 | - | placeholder | **no** |
| `alpha_roof_bare`: Solar absorptance, bare weathered concrete roof | 0.7 | - | aceee_chennai | **no** |
| `alpha_roof_cool`: Solar absorptance, cool-roof finish | 0.4 | - | ens2018 | yes |
| `ach`: Air change rate incl. infiltration | 2.0 | 1/h | placeholder | **no** |
| `air_heat_capacity`: Volumetric heat capacity of air (rho x c / 3600) | 0.33 | Wh/m3K | placeholder | **no** |
| `gain_people`: Internal gain, people (24 h mean) | 1.5 | W/m2 floor | placeholder | **no** |
| `gain_appliances`: Internal gain, appliances and lighting (24 h mean) | 2.5 | W/m2 floor | placeholder | **no** |
| `latitude`: Latitude of Bengaluru point | 12.97 | deg N | nasa_power | yes |
| `albedo`: Ground reflectance | 0.2 | - | duffie_beckman | **no** |
| `solar_constant`: Solar constant | 1367.0 | W/m2 | duffie_beckman | **no** |
| `mean_day`: Day of year used for each month (monthly mean day) | 17.0, 47.0, 75.0, 105.0, 135.0, 162.0, 198.0, 228.0, 258.0, 288.0, 318.0, 344.0 | day | duffie_beckman | **no** |
| `days_in_month`: Days in month (non-leap year) | 31.0, 28.0, 31.0, 30.0, 31.0, 30.0, 31.0, 31.0, 30.0, 31.0, 30.0, 31.0 | day | placeholder | **no** |
| `erbs_low`: Diffuse fraction, sunset angle <= 81.4 deg (a0..a3) | 1.391, -3.56, 4.189, -2.137 | - | duffie_beckman | **no** |
| `erbs_high`: Diffuse fraction, sunset angle > 81.4 deg (a0..a3) | 1.311, -3.022, 3.427, -1.821 | - | duffie_beckman | **no** |
| `t_outdoor`: Monthly mean 2 m air temperature, Jan-Dec | 21.1, 23.52, 26.75, 28.37, 26.97, 24.28, 23.54, 23.31, 23.15, 22.54, 21.14, 20.22 | degC | nasa_power | yes |
| `h_horizontal`: Monthly mean daily global horizontal irradiation, Jan-Dec | 5.4953, 6.2806, 6.607, 6.5966, 6.222, 5.328, 4.7582, 4.8199, 5.2908, 5.0251, 4.6637, 4.7525 | kWh/m2/day | nasa_power | yes |

- `ens2018`: Eco-Niwas Samhita 2018 (ECBC for Residential Buildings), Part I: Building Envelope, Bureau of Energy Efficiency, Annexure 5 (Tables 6, 7), Annexure 8 (Table 17), Annexure 10. URL: https://policy.asiapacificenergy.org/sites/default/files/Eco-Niwas%20Samhita%202018%20%28Energy%20Conservation%20Building%20Code%20for%20Residential%20Buildings%29.pdf. Opened by the author: yes.
- `nasa_power`: NASA POWER Climatology API v2.10.2, 25-year monthly climatology Jan 2001 - Dec 2025 (MERRA2, SYN1DEG), point 12.97 N 77.59 E, parameters T2M and ALLSKY_SFC_SW_DWN. URL: https://power.larc.nasa.gov/api/temporal/climatology/point?parameters=ALLSKY_SFC_SW_DWN,T2M&community=RE&longitude=77.59&latitude=12.97&format=json. Opened by the author: yes.
- `archmind_code`: ArchMind design/geometry.py constants (the same thicknesses the quantities and drawings use). URL: https://github.com/Vk-AtOS/archmind-ai/blob/main/apps/api/archmind/design/geometry.py. Opened by the author: yes.
- `placeholder`: No source. Placeholder chosen by the author of the model, awaiting a cited value. URL: none. Opened by the author: no.
- `duffie_beckman`: Duffie and Beckman, Solar Engineering of Thermal Processes (monthly mean day, Erbs diffuse-fraction correlation, Collares-Pereira and Rabl hourly distribution, Liu-Jordan tilted surface), recalled from memory. URL: none. Opened by the author: no.
- `aceee_chennai`: ACEEE Summer Study 2016, paper 3_820 (cool roof field test, Chennai): baseline concrete roof solar reflectance 0.30. URL: https://www.aceee.org/files/proceedings/2016/data/papers/3_820.pdf. Opened by the author: no.

Constructions (U calculated by the model, default values at the time of writing): 230 mm burnt brick wall with 12 mm
cement plaster both sides about 2.11 W/m2K; 150 mm RCC roof slab with plaster below, bare top about 3.11 W/m2K (the
insulated and cool-roof variants are `roof=roof_rcc_insulated` and `roof=roof_rcc_cool`); concrete floor on ground
with a 1 m soil layer about 1.30 W/m2K; timber door about 2.42 W/m2K; single clear window 5.80 W/m2K.

## Comparing two options

`compare(a, b)` returns b minus a for every numeric output present in both results, at full float precision, keyed by
path (for example `annual.indoor_mean_c`, `months[3].gains_total_w`). Positive means b is higher.

Expected order of magnitude, from `tests/test_thermal.py`: a 1 mm outward move of one external wall of a two-storey
house about 8 m wide changes the annual mean indoor temperature by about 1e-5 K (tests accept 1e-7 to 1e-3 K); the
sign is negative for an outward move and positive for an inward one, and is predicted to first order from the
changes in gains and loss coefficient. Two things are not smooth: `openings()` sizes windows to a whole centimetre,
so a move that crosses a step changes window area in one jump; and moving one floor's wall but not the other creates
an overhang or a larger terrace, where the roof area has a kink. Both are properties of the existing layout code.
A third step: a terrace door appears once the strip beside a smaller upper floor is as wide as the door (0.9 m);
a narrower strip is a ledge with no door (ARCH-203). Moving a ground floor wall in also moves the upper floor wall
(no overhang is allowed) but moving it out does not, so +1 mm and -1 mm are not mirror images of each other.

## Open items

- Placeholders to replace with cited values: air change rate, internal gains, window frame fraction and shading
  factor, wall and bare-roof absorptance, plaster, insulation, floor and soil thicknesses, soil conductivity, floor
  surface resistance, and the Duffie and Beckman constants and correlations.
- An IMD station normal for Bengaluru to cross-check the NASA POWER temperatures.
- No database migration was made: results are computed on request and not stored.
