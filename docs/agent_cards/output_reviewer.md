# Agent card: Output Reviewer (version 1)

- **Job:** check AI-written words before a human sees them.
- **Access:** AI layer only.
- **Model size:** reviewer (never the writer's model).
- **Limits (in code):** code checks first; fails safe if the AI cannot run or is unsure.
- **Tests:** `tests/services/test_money.py` (free). Real AI check (27 Nov 2026): see REPORT_NOTES "Step 8: first real AI check".
