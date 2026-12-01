# Agent card: Ops Review agent (version 1)

- **Job:** raise clarification questions about the SRS.
- **Access:** AI layer only.
- **Model size:** strong.
- **Limits (in code):** up to 8 questions in a fixed form; questions only the client can answer are marked as affecting the client; 3 rounds then the Owner.
- **Tests:** `tests/services/test_srs.py` (stand-in AI). Real AI check (2 Dec 2026): see REPORT_NOTES "Step 10: first real AI check".
