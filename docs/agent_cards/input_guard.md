# Agent card: Input Guard (version 1)

- **Job:** turn a client's cleaned email into a safe summary.
- **Access:** the AI layer only. No tools, no database, no mailbox. Prompt: `prompts/input_guard.v1.txt`.
- **Model size:** small.
- **Limits:** 700 output tokens; one retry on a wrong reply form; code rejects long summaries, links, and attack patterns.
- **Tests:** `tests/services/test_intake.py` (stand-in AI). Real AI check: not run yet.
