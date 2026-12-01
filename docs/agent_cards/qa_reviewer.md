# Agent card: QA Reviewer (version 1)

- **Job:** check the SRS for gaps, conflicts, and tests that cannot pass or fail.
- **Access:** AI layer only.
- **Model size:** strong.
- **Limits (in code):** code checks first (missing parts, vague tests, repeats, price and hours match); if the AI cannot run, that counts as a problem; problems go back to the SRS Writer, 3 rounds then the Owner.
- **Tests:** `tests/services/test_srs.py` (stand-in AI). Real AI check (2 Dec 2026): see REPORT_NOTES "Step 10: first real AI check".
