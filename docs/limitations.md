# Limitations register

What ArchMind v0 does not do, and what its outputs do not mean. Each line was checked against the code or tests named next to it. Anything shown to a buyer must fit inside this list. Last checked: 3 Dec 2026, against the tip of the PR chain (PR #28, commit 63651c3).

In short: ArchMind makes first-draft, concept-level house layouts with basic rule checks and an indicative, partial cost. It is not a substitute for an architect, an engineer or a local authority.

## 1. What a design is

| Limit | Evidence |
|---|---|
| Concept level only. No structural, plumbing, electrical or other services design. Not for construction. | The report page says so (`apps/web/src/app/options/[id]/report/page.tsx`). The IFC holds only site, building, storey, wall, slab, space, door, window, stair and opening objects (`apps/api/archmind/design/ifc.py`). No beams, columns, foundations, roof or services. |
| The terrace wall (the wall of the ground floor roof beside a smaller upper floor) probably needs a beam. No beam is modelled or priced. | Terrace is only a strip of slab (`layout.py`, `_terrace`). No beam exists in the design code. Whether one is needed is for a structural engineer. |
| A pass means only that a provisional rule was met. It is not a statement about the law, and no authority has reviewed a design. Results are pass, fail or unknown. | `apps/api/archmind/design/checks.py`. |
| One plot shape: a regular rectangle. No corner, irregular or sloping plots. No north or sun orientation. The front always faces the road. | `brief.py` takes width and depth only. |
| One or two floors. No basement, stilt, lift or roof room. | `floors: Literal[1, 2]` in `brief.py`. |
| Five room types only: living, dining, kitchen, bedroom, bathroom. At most 10 room lines and 6 of one type. No study, pooja room, utility room, store or garage. | `RoomType` and `RoomRequest` in `brief.py`. |
| Fixed building choices for every market: 3.0 m storey, 230 mm outer wall, 115 mm partition, 150 mm slab, stairs as two equal flights with a landing. | `geometry.py`, `stairs.py`. |
| The generator can return fewer than three options, or none. When none pass, the API answers with an error asking for a larger plot or fewer rooms. | `generate()` in `layout.py`; `routers/projects.py`. |
| Input is a typed form. No PDF, DXF, DWG or customer IFC import. No edit by prompt. | ADR-021. |
| Edits move whole straight walls between the rectangles of the plan, by typed distance (form or API). A wall that has different rooms at its two ends, a room under 900 mm clear, a wall outside the plot or an upper floor wider than the one below is refused. A saved interior is not carried to an edited revision. An edit that breaks a rule is applied and the failing check is shown, so an edited option can fail checks. | `apps/api/archmind/design/edits/`; `docs/edit-engine.md`; `apps/api/tests/test_edits.py`. |

## 2. Plot sizes and rooms

| Limit | Evidence |
|---|---|
| Supported plots are about 30x40, 30x50 and 40x60 ft, with 1 to 3 bedrooms. | A named test runs every 1, 2 and 3 bedroom home, with and without a dining room, on 30x40 ft (`test_every_30x40_home_gets_three_options_that_pass`). 30x40 and 40x60 ft are also tested for zero failed or unknown checks (`test_common_plots_yield_options_with_no_failed_or_unknown_rules`). The 30x50 ft size has one test, for the demo sample (3 bedrooms, no dining room, two floors, one set of setbacks): three options and no failed or unknown check (`test_every_sample_has_three_options_and_no_failed_checks` in `apps/api/tests/test_demo.py`). Other 30x50 ft briefs are not tested. |
| A 20x30 ft plot mostly gives no options. | The only 20x30 ft test uses one bedroom and checks wall faces, not option count (`test_outer_wall_faces_stay_inside_the_setbacks`). There is no test that a 20x30 ft brief succeeds. |
| A brief is rejected if the rooms need more area than the plot allows (a 75 percent room-to-floor ratio is assumed). | `brief.py`; `test_brief_rejects_impossible_plot`. |
| The Bengaluru setback rules cover plots up to 4,000 sq m, in four size bands. A plot above 4,000 sq m has no setback rule, so those checks show unknown. | `rulepacks/bengaluru-residential-v0.json`; `test_far_stops_at_360_and_nothing_is_verified_yet`. |

## 3. Rules

| Limit | Evidence |
|---|---|
| Every rule is provisional. No Bengaluru rule is marked verified. No local architect has checked the pack. | `test_far_stops_at_360_and_nothing_is_verified_yet`; `status_note` in the pack; shown in the app on every project, option and report page. |
| Bengaluru is a working default, not a confirmed market (ARCH-140). The other pack, generic-metric-v0, uses placeholder numbers that are not from any bylaw. | ADR-020; `generic-metric-v0.json`. |
| Car parking is not planned or checked (ARCH-173). | No parking rule, room type or check exists in the code. The pack note lists parking as not covered. |
| The floor-area-ratio value is not confirmed. The pack uses 1.75 up to 360 sq m of plot and notes that changes between 2007 and 2025 still need checking. Above 360 sq m the check shows unknown. | `far.max` in the pack; `test_far_stops_at_360_and_nothing_is_verified_yet`. |
| Several sizes are ArchMind defaults, not bylaws: bedroom, living room and corridor sizes, bathroom area, and dining room size on plots above 120 sq m. | Rules with status `internal` in the pack. |
| Room, stair and window rules come from a 2003 bye-law copy. Later changes are not checked. | `status_note` in the pack. |
| Not covered by the Bengaluru pack: corner plots or plots with roads on two sides, irregular plots, fixed building lines, drain and lake buffers, narrow access (under 3.5 m), ventilation shafts, the 7.5 m limit on distance from a window, and other zones. Stair headroom is not checked. | `status_note` in the pack. |
| Coverage is not limited in the Bengaluru pack (value 1.0): zone coverage limits were not considered. | `coverage.max` in the pack. |
| Height is the number of floors times 3.0 m. Plinth, parapet and stilt are not modelled. | `checks.py`, comment at `height.max`. |
| A missing or disputed rule shows "unknown", never "pass". | `test_unknown_rule_is_unknown_not_pass`; `test_stairs_without_step_rules_are_unknown_not_pass`; `test_window_area_check_fails_when_too_small_and_is_unknown_without_a_rule`. |
| Some checks are our own geometry checks (rooms inside the footprint, no overlap, stairs reachable, each room has a window). They are not bylaws. | `_internal()` in `checks.py`. |

## 4. Quantities and cost

| Limit | Evidence |
|---|---|
| Cost uses sample rates. They are placeholders, not market data, and not from a supplier. | Header line of each file in `apps/api/archmind/design/rates/`; the estimate warns "rates are sample". |
| The estimate is partial and indicative. It is never a quote. | `Estimate.label` is "Indicative estimate - not a quotation" (`estimate.py`). |
| It prices only masonry, slab, flooring, plaster, doors and windows. It leaves out foundations and site work, plumbing, electrical and other services, finishes beyond flooring and plaster, taxes, fees and contractor margin. | `Estimate.exclusions` and the rate file item list. |
| Quantities use wall centrelines and gross wall areas. Openings are not deducted, so masonry and plaster are on the high side. | Docstring of `quantities.py`; method column of each line. |
| The slab is counted over every floor, including under a terrace. No beam, column, parapet or waterproofing is counted. | `quantities.py`. |
| The older sample table (v0) prices windows each, whatever their size, and the estimate warns that the total may be too low. | `estimate.py`; ARCH-174. |
| Own rates can be uploaded. They must price exactly the same items and units. Their accuracy is the uploader's. | `parse_rates` in `estimate.py`. |
| Actual-cost capture is opt-in and only measures the gap to the estimate. No claim about accuracy is made. | `routers/costs.py`; `test_actual_cost_needs_opt_in_and_reports_estimate_error`. |
| The interior studio is a concept visual, with its own indicative estimate from a sample catalogue (placeholder prices, not supplier quotes). It is not added to the building estimate. | `catalog.json` source line; `interior.py`; `Room3D.tsx` text. |

## 5. Other

| Limit | Evidence |
|---|---|
| Layout quality has not been judged by an independent architect. The layout rating feature exists but real ratings are not in the repo. | `routers/ratings.py`; Execution Roadmap notes ARCH-155 needs the owner. |
| Tests are synthetic briefs only. No real customer or partner drawing is used. | `apps/api/tests/`. |
| This repository is public. Source is visible and all rights are reserved. | `LICENSE`, `README.md`. |
| The demo organisation is sample data: three fixed projects made from synthetic briefs, five demo users. It says nothing about real projects. | `apps/api/archmind/demo.py`, `make demo-seed`. |

## 6. Operations and data

| Limit | Evidence |
|---|---|
| Local Docker Compose only: postgres, api, web. No hosted deployment, worker, queue, object store, TLS termination, scheduled backups or high availability. | `infra/docker-compose.yml`; [operations.md](operations.md). |
| Metrics are in-process counters, per API process, lost on restart. `/metrics` is off until a token is set. There is no alerting and no tracing. | `apps/api/archmind/obs.py`, `main.py`. |
| Pilot feedback and usage events stay in the application's own database. Only admins read them, for their own organisation. Usage events cover six fixed steps. Nothing measures time saved or accuracy. | `routers/pilot.py`, `events.py`. |
| Project export is not an import: nothing reads the JSON export back in. Retention is off by default (`ARCHMIND_RETENTION_DAYS=0`) and only lists projects until someone runs it with `--delete`. Nothing schedules it. Backups are outside both. | `retention.py`, `cli.py`; [data-export.md](data-export.md). |
| `Idempotency-Key` is accepted on two writes only: creating a project and creating a brief. Keys expire after 24 hours; expired rows are removed when the organisation next sends a key or when an operator runs `purge-idempotency` (nothing schedules it), and deleting a project deletes its keys. Copies in backups are not removed. | `routers/projects.py`, `idempotency.py`; see Known limits in [operations.md](operations.md). |
| Backups are only as good as the last restore test. The restore scripts were not exercised against the real compose stack when they were written. | [backup-restore.md](backup-restore.md), "Verification status". |
| The knowledge library holds summaries of rules and standards. None has been checked by a professional (`status: summary-unverified`), search is by words only (no embeddings), and it never decides whether a design passes a rule. | `apps/api/archmind/knowledge/`; [knowledge-library.md](knowledge-library.md). |

## 7. Indoor temperature model (ARCH-199)

| Limit | Evidence |
|---|---|
| The indoor temperature is an indicative monthly mean from a simplified steady-state model of one free-running zone. It is not a comfort, energy or code assessment and says nothing about hourly or peak temperatures. | `LABEL` in `design/thermal/assess.py`; [thermal-model.md](thermal-model.md). |
| It has no thermal mass, utilisation factor, night ventilation, shading by neighbours or overhangs, and no thermal bridges. Heavy masonry will behave differently from the monthly mean. | `SIMPLIFICATIONS` in `design/thermal/data.py`; `test_result_states_simplifications_and_label`. |
| Several inputs are placeholders marked `verified: false` (air change rate, internal gains, frame fraction, shading factor, absorptances, some thicknesses, soil). The result lists them in `unverified_figures` and the web card marks them. Absolute temperatures should not be quoted. | `design/thermal/data.py`; `test_assumptions_are_complete_and_sourced`. |
| Climate is Bengaluru only, from gridded NASA POWER data, not an IMD station normal. | `NASA` source in `design/thermal/data.py`. |
| The brief has no plot orientation. The front is assumed to face south unless the user picks a side, and the result says so. | `orientation.assumed`; `test_orientation_mapping_and_assumed_flag`. |
| Window area is sized to a whole centimetre by the layout code, so tiny wall moves change window gain in steps. | `openings()` in `design/walls.py`. |

## 8. Chat assistant (ARCH-201)

| Limit | Evidence |
|---|---|
| The assistant only proposes. Nothing is saved until a person with edit rights presses Apply on a shown preview; the server, not the assistant, applies it through the edit engine. It has no apply tool. | `assistant/providers/claude.py` (`TOOLS`); `test_knowledge_injection_cannot_make_anything_happen`; `test_a_message_gets_an_answer_and_saves_no_design`. |
| The built-in assistant understands a fixed list of phrasings (docs/assistant.md). Anything else gets that list. It asks which room when a name is ambiguous. | `assistant/providers/mock.py`; `test_assistant_mock.py`. |
| With Claude, the wording of the answer is the model's. The server checks only that the reply does not claim compliance, approval or permission (a correction is appended if it does); it cannot check every sentence. The card beside the answer shows the engine's own numbers. Claude path is tested with a stubbed client only; it has not been run against the live API. | `CLAIM_NOTE` in `claude.py`; `test_claims_of_compliance_get_a_correction`. |
| Answers about codes come only from the knowledge library, which holds unchecked summaries and covers little. A question it cannot match gets "I do not know". Built-in search is by words, with one fallback that reads "bedroom" as "room". | `knowledge/lookup.py`; `test_knowledge_with_no_match_says_it_does_not_know`. |
| Room sizes in a proposal card are in metres whatever unit the page uses. Chat messages are not part of the project export or archive. | `assistant/tools.py`; `exports/`. |
| The temperature difference of a small edit is the model's, at full float precision, shown with a unit that never rounds it to zero. A wall inside the house (not on the outside) gives exactly zero because the model sees only the outer envelope and volume; the proposal says so. The result is indicative and inherits every limit of section 7. | `display_kelvin` in `assistant/tools.py`; `test_one_millimetre_on_an_outside_wall_changes_the_temperature_with_the_models_sign`. |
