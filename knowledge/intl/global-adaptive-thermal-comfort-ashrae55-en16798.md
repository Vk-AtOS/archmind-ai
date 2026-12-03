---
id: global-adaptive-thermal-comfort-ashrae55-en16798
title: Adaptive thermal comfort in ASHRAE 55 and EN 16798-1, outline
jurisdiction: global
kind: standard
publisher: Centre for the Built Environment, UC Berkeley (summarising ASHRAE and CEN standards)
source_title: Adaptive comfort model, CBE; pythermalcomfort adaptive functions
source_url: https://cbe.berkeley.edu/research/adaptive-comfort-model
source_date: unknown
retrieved: 2026-12-03
licence: "Standards are paid and copyrighted; CBE web content and open-source code; summarised, not copied"
status: summary-unverified
source_opened: false
topics: [thermal-comfort, adaptive-model, naturally-ventilated, ashrae-55, en-16798]
---

## What it covers
The adaptive comfort model says people in naturally ventilated buildings accept a wider and moving range of indoor temperature, tied to the outdoor temperature. ASHRAE 55 (US) and EN 16798-1 (Europe) both include it. Neither standard was opened, because both are paid. The numbers come from the CBE's open-source calculation code, which cites the standards. Treat every figure as unverified.

## Key points
- CBE says the model entered ASHRAE 55 in 2004. It rests on about 21 000 data sets from 160 buildings (project ASHRAE 884-RP) (CBE adaptive comfort page).
- ASHRAE 55 2020, as coded by CBE: it applies when the prevailing mean outdoor temperature is 10 to 33.5 C (pythermalcomfort adaptive_ashrae).
- Comfort temperature in that code is 0.31 times the mean outdoor temperature plus 17.8 C. The 80 percent acceptability band is plus or minus 3.5 K and the 90 percent band is plus or minus 2.5 K (same code).
- It applies only to spaces without mechanical heating or cooling in operation, with occupants at 1.0 to 1.5 met and free to change clothing between 0.5 and 1.0 clo (same code).
- EN 16798-1:2019, as coded by CBE: comfort temperature is 0.33 times the running mean outdoor temperature plus 18.8 C, valid for 10 to 30 C (pythermalcomfort adaptive_en).
- Category offsets in that code are minus 3 and plus 2 K for category I, minus 4 and plus 3 K for II, and minus 5 and plus 4 K for III (same code).

## Limits and cautions
- The 33.5 C upper limit and the EN offsets must be checked against the standards before any use.
- Locators are file names in a code library, not clauses of the standards.
- The model does not apply to air-conditioned rooms. WHO gives no indoor heat limit (see the WHO Housing and Health card).

## Sources
- Secondary: CBE, Adaptive comfort model, https://cbe.berkeley.edu/research/adaptive-comfort-model. CBE pythermalcomfort source code on GitHub, adaptive_ashrae and adaptive_en.
