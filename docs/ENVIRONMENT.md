# Environment (Mir's setup)

Recorded by Claude Code during the first-session interview, 27 Nov 2026. Items marked "(checked)" were measured on the machine; the rest are Mir's answers.

## Computer

| Item | Value |
|------|-------|
| OS | Windows 10 Pro 10.0.19045 (checked) |
| Shell | Claude Code runs PowerShell 5.1 and Git Bash (checked) |
| RAM | 7.8 GB (checked) |
| Graphics | Intel HD Graphics 520, no separate graphics card (checked) |
| Free disk | C: 3.9 GB (almost full), D: 15.9 GB, E: 47.3 GB (checked) |
| Project folder | `E:\agency-inquiry-desk` (decided) |
| Docker | Not installed, not used (decided) |
| Git | 2.56.0 (checked) |
| Python | 3.14.9 (checked) |
| Node | v26.13.1 (checked) |
| GitHub CLI (gh) | 2.101.0 (checked) |
| Database | SQLite (decided) |
| Viva laptop | This laptop (Mir, 27 Nov 2026) |
| Internet stable? | Yes (Mir) |
| University PC for tests? | No (Mir). The fresh-machine test will be a fresh clone in a new folder with a new Python environment on this laptop. This is weaker than a truly new computer; note in the report. |

Note: C: has only 3.9 GB free. Keep Python caches and virtual environments on E: (inside the project folder) so C: does not fill up.

## Accounts and keys

| Item | Value |
|------|-------|
| Free LLM keys | Google Gemini key from a new project Gmail, saved by Mir in `.env` (27 Nov 2026). Checked with a model-list request (accepted; no AI call made). No billing set up as far as we know. |
| GitHub account | MirAhmedMalik. The private repo goes under this account (Mir). Saved `gh` login on this laptop has expired (checked). |
| Test accounts (Gmail + Calendar, GitHub) | New project Gmail created 27 Nov 2026; the rest at step 11 (Mir). Before then, check GitHub's terms on how many free accounts one person may have. |

## Shared Claude plan

Claude Pro. Claude Code can read the usage numbers itself, so Mir does not need to type `/usage`.

| Reading (27 Nov 2026, about 7:56 pm PKT) | Used | Resets |
|---|---|---|
| 5-hour limit | 15% | 27 Nov, 8:20 pm PKT |
| Weekly limit | 39% | Mon 30 Nov, 9:00 pm PKT |

Extra usage (paid credits): off (checked).

Who uses the plan: **only Mir** (corrected by Mir; the earlier "others, heavy use" meant Mir's own use). Mir also uses it for other projects, so usage is heavy and the limits are shared with that other work. Mir says he follows Anthropic's terms.

Limit rule (Mir, 27 Nov 2026): Claude Code may use up to **80%** of the limit (replaces the 70% default for the 5-hour bar). Mir wants the work done within today's 5-hour limit and will then submit. Claude Code told Mir the full spec cannot fit.

Weekly limit, 30 Nov 2026 only: Mir allowed up to **80%** (the usual stop is 60%).

GitHub (checked 2 Dec 2026): a second free personal account is not allowed; use one free machine account for the test repo (human sets it up). Calendar and Gmail: a new project Gmail already exists (27 Nov 2026).

## Team

| Item | Value |
|------|-------|
| Builder | Mir, with Claude Code |
| Reviewer | Ayan will review (Mir). Assumption: security and governance parts and the final report. Building does not wait for a review unless a rule requires Ayan to be asked. |
| Report writer | Assumption: Mir, with Claude Code's help |

## Ayan's laptop (from 4 Dec 2026)
- Project at D:\agency-inquiry-desk. Python 3.13.5 (Mir used 3.14.9). Setup and 370 free tests pass. No Claude Code: built by hand with Claude chat (free tier).

