---
id: phys-roof-sol-air-temperature
title: "Roof surface heating by sun: sol-air temperature and solar absorptance"
jurisdiction: global
kind: physics
publisher: "PLEA (Passive and Low Energy Architecture International)"
source_title: "PLEA Note 2: Thermal Insulation (A. Zold and S. Szokolay), sections 1.14.5 and 2.11, Data sheet 2"
source_url: https://www.plea-arch.org/wp-content/uploads/PLEA-Note-2-Thermal-Insulation-lowre.pdf
source_date: 1997-01
retrieved: 2026-12-03
licence: "Copyright the authors, all rights reserved; explained in our own words, no tables copied"
status: summary-unverified
source_opened: true
topics: [sol-air-temperature, roof, solar-absorptance, emittance, heat-gain]
---

## What it covers
Why a sunlit roof drives heat into a house far harder than the outdoor air temperature suggests, and how the colour and finish of the roof change that. The sol-air temperature is a single notional outdoor temperature that combines air temperature and sun.

## Key points
- For a surface that gains sun and loses heat to the air: sol-air temperature = outdoor air temperature + (absorptance x solar irradiance) / outer surface conductance. In symbols t_sa = t_o + a x G / h_o, with G in W/m2 and h_o in W/m2K (equations 2.17 and 2.18, section 2.11, p. 39 to 40).
- Heat then flows in as Q = A x U x (t_sa - t_indoor) (equation 2.19). For a roof, the driving difference is the sol-air temperature minus the indoor air temperature, not the air temperature difference (Context, p. 3).
- The outer surface conductance is 1 divided by the outside film resistance. For a normally exposed roof the film is about 0.04 m2K/W, so h_o is about 25 W/m2K (Data sheet 2, p. 60).
- A roof also loses heat by radiating to the sky. For ordinary roof surfaces the PLEA note suggests about 90 W/m2 for clear sky, 50 for partly cloudy and 20 for overcast (section 2.11, p. 40). It is smaller in humid air.
- Solar absorptance examples (Data sheet 2, p. 60): asphalt or bitumen 0.90, red tiles 0.65, white tiles 0.40, white paint 0.30, medium weathered surface 0.80.
- Worked example with assumed round numbers: sunlight 800 W/m2 on a flat roof, h_o 25, air 30 degrees C. With absorptance 0.80 the rise is 0.80 x 800 / 25 = 26 K, so t_sa = 56 degrees C. With white paint (0.30) the rise is 9.6 K, so t_sa = about 40 degrees C. The roof sees 16 K less driving difference.
- Colour as the eye sees it is not enough. A pale surface can still absorb infrared; a white-painted surface has low solar absorptance and high long-wave emittance (section 1.14.5, p. 23).

## Limits and cautions
- The example ignores sky radiation and shading, so it overstates the peak a little. 800 W/m2 is an assumption.
- It is a snapshot. A heavy roof delays and damps the flow (see the thermal mass card).
- Weathered surfaces absorb more than new pale ones: the data sheet lists 0.50 for a light weathered surface and 0.80 for a medium one.

## Sources
- Primary: PLEA Note 2, Thermal Insulation, Zold and Szokolay, 1997, https://www.plea-arch.org/wp-content/uploads/PLEA-Note-2-Thermal-Insulation-lowre.pdf
