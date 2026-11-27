# Agent card: Demo Guide (version 1)

- **Job:** pick up to 2 solutions and write a short note.
- **Access:** AI layer and read-only catalog (no prices).
- **Model size:** strong.
- **Limits (in code):** unknown solutions or a note with prices, dates, links, or hard words go to a human; code builds the PDFs; the email is only a draft.
- **Tests:** `tests/services/test_matching.py` (stand-in AI). Real AI check (fake data, 27 Nov 2026): see `docs/results/matching_first_check.json` and REPORT_NOTES.
