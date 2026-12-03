---
id: phys-adaptive-comfort-ashrae-en
title: "Adaptive comfort lines in ASHRAE 55 and EN 16798-1 (via an open-source implementation)"
jurisdiction: global
kind: physics
publisher: "Center for the Built Environment, UC Berkeley (pythermalcomfort)"
source_title: "pythermalcomfort source: adaptive_ashrae.py and adaptive_en.py"
source_url: https://github.com/CenterForTheBuiltEnvironment/pythermalcomfort
source_date: unknown
retrieved: 2026-12-03
licence: "MIT licence (code); the standards themselves are copyrighted and were not opened"
status: summary-unverified
source_opened: false
topics: [adaptive-comfort, ashrae-55, en-16798, running-mean-temperature, comfort-limits]
---

## What it covers
The constants used to compute the adaptive comfort temperature in ASHRAE 55 and EN 16798-1, as implemented in an open-source library. The standards were not opened, so this is a secondary reading.

## Key points
- ASHRAE 55 adaptive: comfort temperature = 0.31 x t_rm + 17.8 degrees C, where t_rm is the prevailing mean outdoor temperature (adaptive_ashrae.py). Limits are plus or minus 3.5 K for 80 percent acceptability and 2.5 K for 90 percent. It applies for t_rm between 10 and 33.5 degrees C.
- EN 16798-1 adaptive: comfort temperature = 0.33 x t_rm + 18.8 degrees C, applicable for t_rm between 10 and 30 degrees C (adaptive_en.py). Category limits are minus 3, 4, 5 K below and plus 2, 3, 4 K above for categories I, II and III.
- The running mean uses a weighting alpha of 0.8, recommended by EN 16798-1 (running_mean_outdoor_temperature.py).
- An air speed of 0.6, 0.9 or 1.2 m/s raises the upper limit by 1.2, 1.8 or 2.2 K when operative temperature is 25 degrees C or more (adaptive_cooling_effect.py).
- Worked example: at t_rm 24 degrees C, ASHRAE gives 0.31 x 24 + 17.8 = 25.2, with an 80 percent band of 21.7 to 28.7. EN gives 0.33 x 24 + 18.8 = 26.7 degrees C.

## Limits and cautions
- These are code constants, not the standards' text. Verify against the standards before relying on them.
- Both models apply to naturally ventilated spaces where occupants can open windows; they do not apply to air-conditioned rooms.
- Code constants may change between versions. The values here are from the current master branch on the retrieval date.
- The ASHRAE and EN lines differ by over 1 K at the same t_rm.

## Sources
- Secondary: pythermalcomfort, Center for the Built Environment, models adaptive_ashrae and adaptive_en, https://github.com/CenterForTheBuiltEnvironment/pythermalcomfort
