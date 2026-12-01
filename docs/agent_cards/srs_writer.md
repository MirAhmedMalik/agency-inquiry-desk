# Agent card: SRS Writer (version 1)

- **Job:** write the reasons, tests, and plain sentences for the gaps.
- **Access:** AI layer only. Never sees raw client emails.
- **Model size:** writer.
- **Limits (in code):** code builds sections 1, 2, 5, 6, 8, 9, 10 and both printed versions; words must cover exactly the gaps; plain words checked for numbers, promises, hard words.
- **Tests:** `tests/services/test_srs.py` (stand-in AI). Real AI check (2 Dec 2026): see REPORT_NOTES "Step 10: first real AI check".
