---
id: phys-operative-temperature-air-speed
title: "Operative temperature and the cooling effect of air movement"
jurisdiction: global
kind: physics
publisher: "Center for the Built Environment, UC Berkeley (pythermalcomfort)"
source_title: "pythermalcomfort source: operative_tmp.py and adaptive_cooling_effect.py"
source_url: https://github.com/CenterForTheBuiltEnvironment/pythermalcomfort
source_date: unknown
retrieved: 2026-12-03
licence: "MIT licence (code); ISO 7726 and ASHRAE 55 are copyrighted and were not opened"
status: summary-unverified
source_opened: false
topics: [operative-temperature, mean-radiant-temperature, air-speed, fans, comfort]
---

## What it covers
Comfort depends on the radiant temperature of the surfaces as well as on air temperature. Operative temperature combines them. Moving air then cools the skin further.

## Key points
- Operative temperature is a weighted mean of air temperature and mean radiant temperature. In the ISO form: To = (Ta x sqrt(10 v) + Tr) / (1 + sqrt(10 v)), with v the air speed in m/s (operative_tmp.py).
- In the ASHRAE form the weight on air temperature is 0.5 below 0.2 m/s, 0.6 from 0.2 to 0.6 m/s and 0.7 above that (operative_tmp.py).
- In still air the two temperatures count about equally. A hot roof ceiling or sunlit wall raises Tr and so raises To above the air temperature.
- Worked example, round numbers: air 28 degrees C, hot ceiling and walls at 34, air speed 0.1 m/s. ASHRAE form: To = 0.5 x 28 + 0.5 x 34 = 31 degrees C. A room with the same air temperature but surfaces at 28 feels 3 K cooler.
- The adaptive model credits a ceiling or desk fan: air speed of 0.6, 0.9 and 1.2 m/s allows the operative temperature limit to rise by 1.2, 1.8 and 2.2 K, but only above 25 degrees C (adaptive_cooling_effect.py).

## Limits and cautions
- Code constants only; the standards were not opened. A reader should check them.
- The cooling effect applies to occupants who control the air movement; the code does not model humidity.
- Air speed changes the feel, not the air temperature itself.

## Sources
- Secondary: pythermalcomfort, Center for the Built Environment, environment module operative_tmp and adaptive cooling effect, https://github.com/CenterForTheBuiltEnvironment/pythermalcomfort
