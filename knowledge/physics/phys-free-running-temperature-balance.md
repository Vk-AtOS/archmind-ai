---
id: phys-free-running-temperature-balance
title: "Free-running indoor temperature from a simple heat balance"
jurisdiction: global
kind: physics
publisher: "PLEA (Passive and Low Energy Architecture International)"
source_title: "PLEA Note 2: Thermal Insulation (A. Zold and S. Szokolay), section 1.8"
source_url: https://www.plea-arch.org/wp-content/uploads/PLEA-Note-2-Thermal-Insulation-lowre.pdf
source_date: 1997-01
retrieved: 2026-12-03
licence: "Copyright the authors, all rights reserved; explained in our own words, no tables copied"
status: summary-unverified
source_opened: true
topics: [heat-balance, free-running, indoor-temperature, roof, internal-gains]
---

## What it covers
The indoor temperature of an unconditioned room is found by balancing gains against losses. This card gives the balance and a round-number example showing which part of the building dominates.

## Key points
- Envelope conductance is the sum of area x U over all elements, in W/K (equation 1.7, p. 10). Ventilation conductance is 0.33 x V x N (section 1.8, p. 10).
- Steady balance: indoor temperature = (sum of area x U x driving temperature for each surface + 0.33 V N x outdoor + internal gains) / (total conductance). For sunlit surfaces the driving temperature is sol-air temperature, for shaded ones outdoor air (see the roof sol-air card).
- Worked example, a snapshot with assumed numbers: roof 100 m2 (U 1.2, sol-air 56 degrees C), walls 120 m2 (U 1.9, outdoor air 30), ventilation 250 m3 at 2 per hour (q_v 165 W/K, outdoor 30), gains 500 W.
- Conductances: roof 120, walls 228, ventilation 165, total 513 W/K. Weighted outside: (120 x 56 + 228 x 30 + 165 x 30) / 513 = 36.1 degrees C. Gains add 500 / 513 = 1.0 K, so indoor about 37 degrees C, 7 K above outdoor air.
- Without the roof's sun (roof at 30 degrees), the weighted outside would be 30 and indoor about 31, only 1 K above outdoor. The roof is the cause of nearly all the excess.

## Limits and cautions
- Quasi-steady: it ignores mass, so it overstates the afternoon peak and misses evening heat storage.
- The temperatures, U-values and air change rate are assumed for scale; they are not predictions for a particular house.
- If ventilation is large, indoor temperature approaches outdoor air.
- The model is the structure of the calculation, not a replacement for the deterministic thermal model that supplies actual numbers.

## Sources
- Primary: PLEA Note 2, Thermal Insulation, Zold and Szokolay, 1997, sections 1.6 to 1.8, https://www.plea-arch.org/wp-content/uploads/PLEA-Note-2-Thermal-Insulation-lowre.pdf
