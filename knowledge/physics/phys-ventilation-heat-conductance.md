---
id: phys-ventilation-heat-conductance
title: "Ventilation heat flow: 0.33 x volume x air changes per hour"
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
topics: [ventilation, infiltration, air-change-rate, heat-flow, conductance]
---

## What it covers
How much heat moves with the air that enters and leaves a room, and how it compares with heat through the envelope. It is the quantity to use when asked what more or less ventilation does.

## Key points
- Ventilation conductance q_v = 0.33 x V x N, in W/K, where V is room volume in m3 and N is air changes per hour (section 1.8, p. 10). The 0.33 is the volumetric heat capacity of air in Wh/m3K, about 1200 J/m3K (section 1.8; specific heat of dry air about 1005 J/kgK, section 1.2, p. 5).
- Heat flow by ventilation = q_v x (outdoor minus indoor air temperature), in W. It adds to the envelope conductance, the sum of area x U (equation 1.7, p. 10).
- Air density falls as air warms, about 352.6 / (T + 273.15) kg/m3 with T in degrees C (NIST GCR 01-820, equation 3.14), so the 0.33 is a round figure near 20 degrees C.
- Worked example: a 45 m3 room at 0.5 changes per hour has q_v = 0.33 x 45 x 0.5 = 7.4 W/K. At 5 changes per hour (windows open and a breeze) it is 74 W/K. A 5 K temperature difference then moves 37 W at the low rate and 371 W at the high rate.
- Compare the room's envelope: 30 m2 of wall at U 1.9 is 57 W/K. Open windows can swamp the envelope.

## Limits and cautions
- The relation says nothing about whether ventilation helps. If outdoor air is warmer than indoor air, more ventilation brings heat in; it helps only when outdoor air is cooler.
- Moisture is not included; humid outdoor air carries latent load (see the moisture card).
- Real air change rates depend on wind, openings and the stack effect and are hard to predict; the figures above are assumed.

## Sources
- Primary: PLEA Note 2, Thermal Insulation, Zold and Szokolay, 1997, section 1.8, https://www.plea-arch.org/wp-content/uploads/PLEA-Note-2-Thermal-Insulation-lowre.pdf
- Secondary: Axley, Application of Natural Ventilation for US Commercial Buildings, NIST GCR 01-820, 2001, equation 3.14, https://www.nist.gov/document/nist-gcr01-820pdf
