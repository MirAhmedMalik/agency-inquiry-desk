# Agent card: Matching (version 1)

- **Job:** label every requirement against the catalog.
- **Access:** AI layer and read-only catalog (no prices).
- **Model size:** strong.
- **Limits (in code):** code checks the proof; any doubt becomes needs_human.
- **Tests:** `tests/services/test_matching.py` (stand-in AI). Real AI check (fake data, 27 Nov 2026): see `docs/results/matching_first_check.json` and REPORT_NOTES.
