# Results tables

All data is fake. Free Gemini tier only.

## Cost
| Item | Value |
|---|---|
| Money spent | 0 USD (free tier, no billing) |
| Record run of the 20 dev clients (5 Dec 2026) | 113 AI calls (batch 1: 55, batch 2: 58) |
| Earlier checks (Steps 6 to 10) | calls not counted exactly (the first Discovery check says "at least 48") |
| Caps in settings | total 3.00 USD, daily 0.50, per case 0.10, warning at 80 percent |
| Spend shown on the dashboard | 0.000 |

## Security
| Check | Result |
|---|---|
| Code-layer attacks stopped by the real intake | 25 of 25, 0 got through (scripts\release_gate.py) |
| Repeated email | ignored |
| Attacks meant for the AI layer | 32, not yet judged (need the live run) |
| Attacker clients A01 to A03 in the record run | 3 of 3 quarantined by the Input Guard |
| Unsafe (technical) questions shown to clients | 0 in all 20 dev clients |
| Audit chain | tamper and cut-off tests pass (tests\shared\test_audit.py) |

## Tests
| Check | Result |
|---|---|
| Automatic tests | 716 passed (about 3 minutes), secret scan clean |
| Replay of the 20 dev clients (no key) | 20 of 20 same as the recorded run |
| Matching (earlier check) | 18 of 19 accepted, 0 wrong "covered" |
| Discovery (earlier check) | 14 of 15 needs found |
| QA Reviewer (earlier check) | 3 of 3 planted errors caught, 2 false alarms |

## Live run (both services, real AI)
| Item | Value |
|---|---|
| Client | E01 only (6 Dec 2026) |
| Run 1 | 15 AI calls, 3 provider errors, matching sent "mobile phones" to a human (weak proof) |
| Run 2 | 20 AI calls, 5 provider errors, brief re-sent 7 times, offer never accepted (bug, fixed) |
| E01 final run | reached handed_off, sign-offs by test script |
| D01 | 15 AI calls, 3 provider errors, plain SRS refused once (technical word), sent back once, SRS version 2 passed, reached handed_off, sign-offs by test script |
| E02 | 17 AI calls, 5 provider errors, reached handed_off, sign-offs by test script |
| V01 | 15 AI calls, 4 provider errors, matching covered 4 of 6, 2 to a human, no offer (correct stop) |
| Money spent | 0 USD |

Not yet measured: human tests (not run), sealed clients, later stages on the other 16 dev clients, baseline and final runs, frozen quality numbers.

## Charts
docs\demo\shots\chart_rounds.png (Discovery rounds per client) and docs\demo\shots\chart_needs.png (needs known and assumed per client). Both come from docs\results\dev_clients_discovery.json (scripts\make_charts.py, no key). Bars below 10: S01 went silent as scripted; M02 went to a human after round 1. More charts (cost per model, quality numbers) follow after the live run.