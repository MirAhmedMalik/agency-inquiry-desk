# Agent card: Handoff agent (version 1)

- **Job:** create the private repo, tasks, and calendar events after an approved plan.
- **Access:** Only the tool server in mcp_servers. No AI.
- **Model size:** none (plain code).
- **Limits (in code):** the plan Mir's Approver read is exactly what runs; one approval token starts one run; finished steps are never repeated; nothing is deleted.
- **Tests:** `tests/services/test_handoff.py` (fake GitHub and Calendar). Never run against the real services yet.
