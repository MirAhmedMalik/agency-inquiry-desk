# Agent card: Requirements Translator (version 1)

- **Job:** turn the brief into separate requirements.
- **Access:** AI layer only. Never sees raw client emails.
- **Model size:** strong.
- **Limits (in code):** 1 to 20 items, 200 characters each; otherwise a human.
- **Tests:** `tests/services/test_matching.py` (stand-in AI). Real AI check: not run yet.
