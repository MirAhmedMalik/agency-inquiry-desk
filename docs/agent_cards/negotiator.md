# Agent card: Negotiator (version 1)

- **Job:** pick a move in price talks.
- **Access:** AI layer only; sees no prices or client identity.
- **Model size:** strong.
- **Limits (in code):** fixed list of moves; code writes amounts from the checked quote; no discounts; 3 rounds.
- **Tests:** `tests/services/test_money.py` (free). Real AI check (27 Nov 2026): see REPORT_NOTES "Step 8: first real AI check".
