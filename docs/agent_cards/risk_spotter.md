# Agent card: Risk Spotter (check 1) (version 1)

- **Job:** flag scams, out-of-scope work, impossible requests.
- **Access:** AI layer only.
- **Model size:** small.
- **Limits (in code):** code rules run first; the AI cannot remove their flags; flags only, no decisions.
- **Tests:** `tests/services/test_matching.py` (stand-in AI). Real AI check (fake data, 27 Nov 2026): see `docs/results/matching_first_check.json` and REPORT_NOTES.
