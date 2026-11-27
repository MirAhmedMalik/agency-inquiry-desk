# Agent card: Discovery (version 1)

- **Job:** find out what the client really needs, in plain words.
- **Access:** the AI layer only. No tools. Sees one case's facts, its own last questions, and the Input Guard summary. Prompt: `prompts/discovery.v1.txt`.
- **Model size:** strong.
- **Limits (in code):** 4 rounds (+1 after a demo); up to 5 questions; "Not sure" added by code; a known answer is never silently replaced; unsafe or technical questions are dropped; every email is a draft a human must approve.
- **Tests:** `tests/services/test_discovery.py` (stand-in AI). Real AI check: not run yet.
