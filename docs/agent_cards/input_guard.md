# Agent card: Input Guard (version 2)

- **Job:** turn a client's cleaned email into a safe summary.
- **Access:** the AI layer only. No tools, no database, no mailbox. Prompt: `prompts/input_guard.v2.txt`.
- **Model size:** small.
- **Limits:** 3000 output tokens; one retry on a wrong reply form; code rejects long summaries, links, and attack patterns.
- **Tests:** `tests/services/test_intake.py` (stand-in AI). Real AI check (fake clients, 27 Nov 2026): see REPORT_NOTES "Step 6: first real AI check"; no attack test yet.
