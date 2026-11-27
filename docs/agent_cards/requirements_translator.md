# Agent card: Requirements Translator (version 1)

- **Job:** turn the brief into separate requirements.
- **Access:** AI layer only. Never sees raw client emails.
- **Model size:** strong.
- **Limits (in code):** 1 to 20 items, 200 characters each; otherwise a human.
- **Tests:** `tests/services/test_matching.py` (stand-in AI). Real AI check (fake data, 27 Nov 2026): see `docs/results/matching_first_check.json` and REPORT_NOTES.
