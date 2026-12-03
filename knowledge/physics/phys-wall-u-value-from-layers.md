---
id: phys-wall-u-value-from-layers
title: "Wall U-value from layer and surface resistances"
jurisdiction: global
kind: physics
publisher: "PLEA (Passive and Low Energy Architecture International); Bureau of Energy Efficiency, India (secondary)"
source_title: "PLEA Note 2: Thermal Insulation (A. Zold and S. Szokolay)"
source_url: https://www.plea-arch.org/wp-content/uploads/PLEA-Note-2-Thermal-Insulation-lowre.pdf
source_date: 1997-01
retrieved: 2026-12-03
licence: "Copyright the authors, all rights reserved; explained in our own words, no tables copied"
status: summary-unverified
source_opened: true
topics: [u-value, wall, thermal-resistance, surface-resistance, heat-flow]
---

## What it covers
How the U-value of a wall is built up from the thermal resistance of each layer plus the air films on both faces. It is the base relation behind every statement about what a wall change does to heat flow. It is a steady-state method: it assumes fixed temperatures on both sides.

## Key points
- Resistance of one layer: R = b / lambda, in m2K/W, where b is thickness in m and lambda is conductivity in W/mK (eq. 1.2, p. 7).
- Layers in series add their resistances (eq. 1.3, p. 7).
- The air film on each face adds a surface resistance, Rsi inside and Rso outside. It depends on the surface position, the direction of heat flow and air movement (section 1.4, p. 7).
- U = 1 / (Rsi + sum of layer R + Rso), in W/m2K (section 1.6, p. 8).
- Default films in the Indian residential code: walls Rsi 0.13 and Rso 0.04 m2K/W; roofs Rsi 0.17 and Rso 0.04 (Eco-Niwas Samhita 2018, Table 6, p. 22). The PLEA data sheet gives similar values for a normally exposed wall (Data sheet 2, p. 60).
- Worked example with round numbers: a 230 mm solid burnt clay brick wall (lambda 0.74 W/mK, ENS 2018 Table 7) with 12 mm cement plaster each side (lambda 0.721). Brick R = 0.23 / 0.74 = 0.31. Plaster R = 2 x 0.012 / 0.721 = 0.03. Total with films = 0.31 + 0.03 + 0.13 + 0.04 = 0.51 m2K/W. U = 1 / 0.51 = about 1.9 W/m2K.
- Adding 25 mm expanded polystyrene (lambda 0.035) adds R = 0.71. Total 1.22, so U falls to about 0.8 W/m2K.
- A layer of thin metal has almost no resistance, so only the two films count (section 1.7, p. 9).

## Limits and cautions
- Steady state only. It says nothing about the delay or damping that heavy walls give (see the thermal mass card).
- It ignores thermal bridges, mortar joints and moisture in the wall; real walls usually do slightly worse.
- Conductivity varies with density and moisture. The values above are catalogue values, not measurements of a particular wall.
- ENS 2018 asks that U-values be rounded to one decimal place (footnote 18, p. 8).

## Sources
- Primary: PLEA Note 2, Thermal Insulation, Zold and Szokolay, first published 1997, https://www.plea-arch.org/wp-content/uploads/PLEA-Note-2-Thermal-Insulation-lowre.pdf
- Secondary: Eco-Niwas Samhita 2018, Part I Building Envelope, Bureau of Energy Efficiency, December 2018, Tables 6 and 7, https://policy.asiapacificenergy.org/sites/default/files/Eco-Niwas%20Samhita%202018%20%28Energy%20Conservation%20Building%20Code%20for%20Residential%20Buildings%29.pdf (used for default films and conductivities).
