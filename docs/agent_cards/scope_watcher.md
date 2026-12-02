# Agent card: Scope Watcher (version 1)

- **Job:** compare a later client request with the agreed SRS and suggest: included, goodwill, change order, declined, or unsure.
- **Access:** AI layer only. No tools.
- **Model size:** strong.
- **Limits (in code):** it only suggests; a human decides; an unusable answer becomes "unsure"; "included" must name a real requirement.
- **Tests:** `tests/services/test_after_deal.py` (stand-in AI). Real AI check: not run yet.
