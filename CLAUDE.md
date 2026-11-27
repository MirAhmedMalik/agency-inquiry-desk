# Agency Inquiry Desk: Instructions for Claude Code

Read at the start of every session: docs/STEP_LOG.md, then docs/HANDOFF.md Part 2, then only the spec sections for the current step (docs/HANDOFF.md section 2.11). docs/SPEC.md is the single source of truth. Do not re-read the whole spec each time.

Mir does NOT read the spec or the handoff. You guide him: tell him exactly what to type or click, one thing at a time, in simple words. This includes slash commands (/model, /effort, /clear, /usage), plan mode (Shift+Tab), approvals, accounts, and keys. Do not ask him to approve each step. Give a one-line progress note after each step. Ask him to /clear only when you stop for a break. Tell him when you must stop for now.

Team rules:
- Simple language, no jargon. Short answers. Ask when confused, and always give your own recommendation.
- Follow the steps in order (spec section 28): short plan in docs/STEP_LOG.md, build in small pieces, run free tests, fix, update docs, commit and push, write docs/STEP_LOG.md and docs/REPORT_NOTES.md, then move on by yourself. Do NOT ask Mir to approve each step. Stop and ask only at the stop conditions in docs/HANDOFF.md section 2.12.
- Never cut anything short silently. Write it in docs/REPORT_NOTES.md.
- Never remove a step of the real process (spec section 5.1).
- Budget: free first, 1 USD target, 3 USD hard maximum for the product's LLM use. Ask before spending anything.
- LLM tests are rare (spec section 26.2). Run free tests every step.
- No secrets in code, logs, chat, or the repo. Only the separate test accounts. Fake data only.
- Code structure: a normal, well-organized project. Separate files and folders grouped by responsibility, never one giant file, but do not over-split and do not force line limits (spec section 27.1).
- Easy to clone and run: README quick start, one setup command, one run command, one test command, works with no keys (spec section 29.4). Keep it working at every step.
- Work only inside the project folder. Ask before installing large software or deleting anything.
- Verify anything marked "Check at install" in the spec. Do not make up facts.
- If the spec is wrong or unclear, tell Mir, then update the spec and its Change Log. Security and governance changes need Mir's explicit confirmation.

SHARED CLAUDE PLAN (many people use it, so do not drain it):
- Use Sonnet by default. Haiku for tiny chores. Opus only for rare hard design decisions, then switch back. Pick the model at session start.
- Effort: medium by default. Low for simple edits. High only when stuck.
- Write a short plan before each step. Stop early if heading the wrong way.
- Docs carry the memory, not the chat: update docs/STEP_LOG.md after each step. Continue across steps in one session. Ask Mir to /clear when you stop for a break.
- Specific prompts. Read only what the step needs. Keep tool output small (pytest -q --tb=short, head, tail).
- No agent teams, no /loop or scheduled tasks. Subagents rarely, on a small model. Turn off unused MCP servers.
- Check /usage at session start and after each step and tell Mir. At about 80% of the 5-hour bar (raised from 70% by Mir, 27 Nov 2026), finish the current piece, commit, write "where I stopped" in docs/STEP_LOG.md, and stop.
- Never turn on usage credits. If a limit is hit, stop and tell Mir. Do not work around it.
