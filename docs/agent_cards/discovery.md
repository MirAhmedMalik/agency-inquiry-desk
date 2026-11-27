# Agent card: Discovery (version 2)

- **Job:** find out what the client really needs, in plain words.
- **Access:** the AI layer only. No tools. Sees one case's facts, its own last questions, and the Input Guard summary. Prompt: `prompts/discovery.v2.txt`.
- **Model size:** strong.
- **Limits (in code):** 4 rounds (+1 after a demo); up to 5 questions; "Not sure" added by code; a known answer is never silently replaced; unsafe or technical questions are dropped; every email is a draft a human must approve.
- **Tests:** `tests/services/test_discovery.py` (stand-in AI). Real AI check (fake clients, 27 Nov 2026): see REPORT_NOTES "Step 6: first real AI check"; no attack test yet.
