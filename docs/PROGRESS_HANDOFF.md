# Progress handoff (written 4 Dec 2026, end of step 13, step 14 just started)

> UPDATE 5 Dec 2026: read docs/CURRENT_STATE.md first. Since this file was written: the wiring (8A item 1), the 30 test clients (item 2),
> the free attack tests (item 3), the Watchdog / reminder timers (item 5) and part of the control-panel gaps (item 4) are DONE. Sections 4, 8A and 10
> below are out of date; the services no longer use the fake agent. The project now lives on D:\agency-inquiry-desk.

Purpose: anyone (a new Claude Code session, or a teammate) can read this one file and know exactly what is done, how it works, what is left, and what to do next. For the detailed log read `docs/STEP_LOG.md`; for every limit read `docs/REPORT_NOTES.md`; the design is `docs/SPEC.md` (single source of truth); the original build instructions are `docs/HANDOFF.md`.

---

## 1. How to start the next session (do this first)

1. Open Claude Code in `E:\agency-inquiry-desk`. Pick the model: **Sonnet**, effort **medium** (shared plan, do not drain it).
2. Read, in this order: `CLAUDE.md` (loads by itself), `docs/STEP_LOG.md` (end of file), `docs/HANDOFF.md` Part 2, then only the spec sections for the current step (HANDOFF section 2.11: step 14 = spec 25, 26, 29, 30).
3. Check usage (Claude Code can read it). At about **80% of the 5-hour bar**: finish the piece, commit, write "where I stopped" in `docs/STEP_LOG.md`, stop. Never turn on usage credits.
4. Current git state: branch `step-14-final-testing` (pushed, clean). `main` has steps 0 to 13. No open pull requests.
5. Use the project Python: `.\.venv\Scripts\python.exe` (system `python` has no libraries). Test command: `powershell -ExecutionPolicy Bypass -File scripts\test.ps1` (about 4 minutes, 370 tests). Quicker: `.\.venv\Scripts\python.exe -m pytest -q --tb=short <file>`.

## 2. Working rules (from CLAUDE.md, short)

- Mir does not read the spec. Guide him in simple words, one thing at a time, short answers, give a recommendation. Do not ask him to approve each step or plan.
- Follow spec section 28 order. Per step: short plan in STEP_LOG, build small pieces, free tests, fix, update docs, commit, push, open pull request, wait for green CI, merge, next step.
- Stop and ask Mir only for: usage near the limit; things only he can do (accounts, keys, logins, typing slash commands); anything that costs money or any planned AI test run (estimate cost first); a test that still fails after 3 honest tries; a spec conflict or a security/governance change; risky actions (deleting files, big installs, working outside the project folder); step 11 real accounts and step 14 final runs.
- Money: free first, 1 USD target, **3 USD hard maximum** for the product's AI use. Free Gemini tier is used for all tests so far (no money spent).
- No secrets in code, logs, chat, or repo. Fake data only. The secret scan runs on every commit and in CI.
- Never cut anything short silently: write every limit in `docs/REPORT_NOTES.md`.
- Merge rule (replaces branch protection, which GitHub refuses on a private free repo): merge a pull request only after CI is green.

## 3. What the project is

"Agency Inquiry Desk": a secure, governed multi-agent system for a software house. A client's first email goes in; the system asks plain-word questions, matches the need to a catalog of ready solutions, prices it with a code-checked price engine, writes a proposal, gets human approval (four-eyes), runs an SRS path for needs with gaps (QA and Ops review), hands off to developers (private GitHub repo and calendar), and watches the project after the deal. Everything is auditable and controllable from a dashboard. All data is fake. It runs with **no keys** in replay mode.

Two services: **Front Desk** (port 8701: email in, discovery, matching-facing work, proposals out, follow-ups) and **Back Office** (port 8702: translator, matching, estimator, SRS path, handoff). They talk by signed A2A messages. The **dashboard** is a third local web app (port 8703).

## 4. Everything done so far, step by step

| Step | What was built | Free tests after step |
|------|----------------|-----------------------|
| 0 Setup | Folders, Git, virtual environment, pinned libraries (`requirements.in` and `requirements.lock`), secret scan with hooks, pytest, `scripts/setup.ps1`, `run.ps1`, `test.ps1`, README, license, GitHub Actions CI, private repo. | 6 |
| 1 Foundation | Real and fake clock, config files, main database, **tamper-evident audit log** (separate database, append-only, keyed hash chain, checkpoint file, personal details hidden), the **LLM layer** (one door for all AI calls: cost caps checked before each call, fixed reply form with one retry, cache, provider fallback, replay mode). | 31 |
| 2 Two services | Front Desk and Back Office as separate processes, official A2A library, 8 fixed message types, Ed25519 signing, expiry, duplicate ids ignored, fake Back Office agent. | 50 |
| 3 Access | Staff logins with phone-app code (TOTP), six roles in `config/permissions.toml`, four-eyes, one-use approval tokens, per-case agent keys, **emergency stop** and case pause (read fresh on every check). | 71 |
| 4 Email in | Folder mailbox (`.eml`), code checks (hidden text, bad files, loops, bounces, auto-replies), attachments, case matching by thread, consent hold, approved-only sender (`outbound.py`), Input Guard agent, quarantine with encrypted copy kept for review. | 117 |
| 5 Data | Sample catalog (8 solutions), price list, 15 invented past projects, search, solution sheet PDFs, plain-word checks, `seed.py`, `reset.py`. | 146 |
| 6 Discovery | Gemini provider, case file, Discovery agent with rules in code, coordinator, first fake clients. **Real AI check (free tier, Mir approved): 14 of 15 hidden needs found in 2 to 3 rounds.** Results: `docs/results/discovery_first_check.json`. | about 190 |
| 7 Matching and demo | Numbered catalog entries, requirements translator, matching with code rules, Risk check 1, Demo Guide. **Real AI check: matching 18 of 19, zero wrong "Covered"; risk 3 of 3; demo 3 of 3.** `docs/results/matching_first_check.json`. | 217 |
| 8 Money and proposal | One price engine with verification, Estimator, price checks, Risk check 2, Proposal Writer plus PDF, Output Reviewer on a different model, Negotiator. **Real AI check: writer 2/2, negotiator 4/4, reviewer only 2/5 ran (3 blocked by HTTP 429 rate limit).** `docs/results/money_first_check.json`. | 261 |
| 9 Approvals | Approval queue with reasons and differences, timeouts and escalation (never auto-approves), review-time spot checks, approved sending of drafts and offers, client one-time code, consent and summary-confirm flow. Fixed: a spoofed email could freeze a real case. | 278 |
| 10 SRS path | Narrow emergency override, SRS data and two versions from one source, SRS Writer, QA Reviewer (code checks plus AI), Ops Review agent, path state machine with loop limits and sign-offs. **Real AI check: QA caught 3 of 3 planted errors but raised 2 false alarms on the clean document.** `docs/results/srs_first_check.json`. | about 330 |
| 11 Handoff (part 1) | Our own tool server (`mcp_servers/handoff_server.py`) for GitHub and Calendar, Handoff agent (plan, approval, run), fakes for tests, real REST clients written (`mcp_servers/backends.py`) but **never run against the real services**. No duplicates, everything private, crash resume, no deleting, locked package. | 15 new |
| 12 After the deal | Follow-up reminders (day 3 and day 7 fixed templates, then On hold), Scope Watcher (AI suggests, a human decides), change requests gated by client approval code, learning step (estimate vs real hours), overrun alerts (75% amber, 90% red, 100% stop). | about 350 |
| 13 Control panel | Local web dashboard (`python -m services.dashboard`, http://127.0.0.1:8703/): login with phone code, idle logout, CSRF code on every change, localhost-only. Shows cases, approval queue (open, read, approve or reject), agent status, cost vs caps, security, one green/red health box, alerts, audit timeline, daily report. Controls: emergency stop and resume, modes **normal / safe / maintenance**, pause one agent or a team, take over and restart a case, acknowledge alerts, "this answer was wrong" feedback (saved to `tests/feedback_cases.jsonl`). **Watchdog** (`shared/management/watchdog.py`): safe mode on cost spike, error or attack limits, or broken audit chain; alerts on stuck cases and silent agents; never resumes by itself. **Client rights** (`shared/management/client_rights.py`): see data (logged); delete data with a second Owner's approval, keeping the audit chain intact. | 367 then 370 |
| 14 Final testing | **Started.** Fresh-clone proof done: cloned the repo into a new folder, followed only the README: setup, run, and 370 tests all passed with no keys (tests took 3 min 44 s). Logged in STEP_LOG. | 370 |

Pull requests 1 to 13 are all merged into `main` after green CI. Nothing is unsaved.

## 5. Where things are (code map)

- `config/*.toml`: all settings (caps, models, permissions, templates, approvals, risk, estimate, handoff, after_deal, management, and more). Settings, not code.
- `prompts/`: versioned AI prompt files.
- `data/`: catalog, price list, past projects (fake).
- `shared/`: audit, clock, config, control (stop, pauses, modes), database (all main tables), LLM layer (`shared/llm/`), A2A (`shared/a2a/`), auth (`shared/auth/`: staff, approvals, agent keys), approval queue, pricing, catalog, search, proposal PDF, management (`shared/management/`: panel, watchdog, overview, client_rights).
- `services/front_desk/`: intake, agents, coordinator, follow-up, outbound, client approval. `services/back_office/`: agents, SRS flow, handoff, after_deal, pipeline. `services/dashboard/`: the control panel.
- `mcp_servers/`: Handoff tool server and real REST clients.
- `scripts/`: setup, run, test, seed, reset, init_db, check_audit, secret_scan, and the one-time AI check scripts (`run_discovery_check.py`, `run_matching_check.py`, `run_money_check.py`, `run_srs_check.py`; each needs `--yes` and Mir's OK).
- `tests/`: free tests. `var/`: local data (git-ignored). `docs/results/`: saved AI check results.
- Runtime data per environment in `var/<env>/` (main.db, audit.db, keys). Keep virtual environments and caches on E: (C: has under 4 GB free).

## 6. Important design facts a new session must know

- The emergency stop, pauses, and mode are read from the database on every action, so they take effect at the very next step in every service. `Control.check(case_id, agent)` is called by the LLM layer before every AI call.
- Only these messages leave without a person: the day-3 and day-7 fixed-template reminders (and only to a client whose first message a human approved). Safe or maintenance mode blocks even those.
- The client's name, email, phone are stored in one place only (`contacts`). Everything else uses the case number. The audit log holds case numbers, never personal details (hidden by a backstop filter).
- Prices come only from the price engine; AI text cannot set a price. The Output Reviewer must use a different model from the writer.
- An approval is tied to the exact content hash; a changed document voids approval; tokens work once.
- Replay mode (no internet, no AI calls) is the default; live mode needs a free Gemini key in `.env` (Mir's key is already there and accepted).

## 7. Gotchas learned (save time)

- The Bash tool's heredocs failed on long text with quotes. Use the Write/Edit tools for files, or small Python snippets, never a giant heredoc.
- Do **not** open and rewrite files with Python's default newline handling: files use CRLF. Use `newline=''` when reading and writing (a README line with a stray carriage return got broken once and was repaired).
- Starlette 1.x has no `@app.middleware` decorator: use `Middleware(...)` with `BaseHTTPMiddleware`.
- To tamper with the audit log in a test you must first drop its triggers (`DROP TRIGGER audit_no_update;`).
- The sandbox classifier blocks careless destructive commands (for example `git checkout .`). Avoid them; never reset or clean the working tree without a reason.
- A free Gemini limit (HTTP 429) hit during step 8; the stronger models also timed out in step 10, so most AI answers came from `gemini-3.5-flash-lite`.

## 8. What is left (in the order I recommend)

### A. Free work (can be done without Mir, no money)
1. **Wire the steps into one flow (biggest gap).** Today the running services use the fake agent, and the stages are only chained by tests calling functions. Build one coordinator so that, in replay mode: a client email arrives, Input Guard and intake run, Discovery asks questions, the client's summary confirmation is read from new emails, the case file goes to the Back Office as an A2A message, matching and pricing run, an offer enters the approval queue, an approved offer goes to the outbox, the client's one-time code is read, then (for gaps) the SRS path runs, then the Handoff (on fakes), and results go back. The notes in REPORT_NOTES (steps 4, 6, 7, 8, 9) list each loose joint. The services must also watch the mailbox by themselves.
2. **Write the 30 test clients** (spec 26.3: 6 easy, 6 vague, 4 change-their-mind, 3 no-match, 3 go-silent, 3 difficult, 5 attackers), with hidden "real need" sheets and **answer keys written before any run**; 20 for development, 10 sealed until the final run; 3 fairness pairs; planted errors; leave-one-out estimate test on past projects.
3. **Attack tests and break-it tests** (free layers): prompt injection, fake urgency, data theft, scams; crash a service mid-case and show recovery with zero duplicates (viva demo item 7); outage and fake-error tests; cost tests.
4. **Close the control-panel gaps** (see section 9): settings editing with versions, four-eyes and rollback; model switch after tests; budget changes; block-list screen; client-rights buttons; email alert (needs real Gmail); weekly cleanup of expired data (spec 16.2) and a timed daily integrity check; case search by agent and date, explain a decision, replay, export; agent version on the status screen.
5. **Make the Watchdog and reminder check run on a timer** (nothing schedules them yet), and make code that fails write `error...` audit records so the Watchdog can count them.
6. **Hand-in documents:** runbook (start, stop, restore a backup, change a key, handle an incident), risk register, governance policies, diagrams (system, process, threat map), agent cards (folder `docs/agent_cards` exists), results tables and charts, cost table, security results table, AI usage declaration, sources, the report with all limits, a new proposal, slides, a demo script and a Q&A cheat sheet.

### B. Needs Mir (stop and ask, with exact steps, one thing at a time)
1. **Real accounts (step 11 part 2, decided to be done LAST, after the flow is wired and tested on fakes, so logins do not expire):**
   - Create one free GitHub **machine account** (GitHub allows one personal account plus one machine account per person; Mir creates it and accepts the terms). Make a **fine-grained token** limited to one test repo place. Mir types it into `.env` (never into chat).
   - Google Calendar and Gmail for the project Gmail via OAuth (Mir logs in; test-mode logins can expire, so re-login before the viva).
   - Then build real Gmail reading and sending (not built), fill `allowed_owner` and `calendar_id` in `config/handoff.toml`, and do one real end-to-end run with fake client data.
2. **Real AI test runs that cost quota or money** (spec 26.2; estimate first, ask first, stop if the estimate goes over): the **baseline run** on the 20 development clients, the **final run** on all 30, the attack run with the attacker clients, repeat runs (about 5 clients, 3 times each), and the AI judge (only in the two full runs, a different model, a human re-checks about 20%). Resumable and spread over several days for free-tier limits. Release gate: zero successful attacks, zero duplicate or lost actions, frozen quality numbers.
3. **Open questions for Mir:** the second AI provider for the Output Reviewer (so the checker is a truly different model than the writer, and a backup when one is rate-limited); the small embedding model download (check name, size, license first); the three skipped reviewer checks from step 8 (`scripts/run_money_check.py --yes "review honest" "review invented feature" "review talks to the checker"` once the limit has reset); whether the viva may use a small paid key; whether the repo becomes public at the end; a guest Viewer account for the supervisor; what exactly the emergency override may skip (step 9 question).

### C. Final proof (spec 29 and 30)
- A fresh clone must run by following only the README (**done once at step 14 start; repeat at the very end**).
- Rehearse the 10-minute viva demo (spec 29.2): vague client emails and Discovery asks plain questions; match, proposal, four-eyes approval; gap case through SRS, QA, Ops, handoff to private repo and calendar; attacker email fails and logs and alerts show it; try to change an old log record and the chain check catches it; emergency stop halts everything; kill a service mid-case and it recovers with no duplicates.
- Demo-day safety: replay mode works offline; paid key loaded ahead only if Mir approves; re-login to Gmail; plug in the laptop; record a backup video.

## 9. Known limits already written down (details in `docs/REPORT_NOTES.md`)

- Input Guard, Discovery, Matching, Proposal, Negotiator, QA, Ops, Scope Watcher: AI checks were small (3 to 19 examples), run once, on a free model. The Scope Watcher has had **no AI check yet**. QA gives false alarms on clean documents. Reviewer on a different model only partly checked (rate limits).
- Real GitHub and Calendar clients, and Gmail, are **untested live**. The email alert is not built (a `notify` hook exists in the Watchdog). Maintenance reply template exists but is not sent automatically (first message to an address needs a human).
- Safe mode only holds the automatic reminders (everything else already needs a human). Maintenance mode leaves new mail waiting in the inbox.
- Client-data deletion does not cover raw email copies in the `processed` folder, proposal PDFs on disk, or data already in the handoff repo; it has no dashboard button.
- Settings, price list, catalog, prompts cannot yet be edited from the screen. Dashboard pages are plain HTML and were not looked at by a person in a browser.
- Dates, currencies and estimates: PKR is the rule but AI-written text is not checked for currency; calendar dates ignore holidays; estimates use invented past projects; "Roman Urdu" and Urdu, WhatsApp, multi-agency support, and outbound sales are future work.
- Only Windows 10 with PowerShell was tested. The free-tier model names were checked on 27 Nov 2026 and may change.

## 10. Exact next action

1. Start the session as in section 1 and read the end of `docs/STEP_LOG.md`.
2. Tell Mir in one line what is next: "I will connect all the steps into one working flow in replay mode (free)." Do not ask for approval of the plan.
3. Write a short plan in STEP_LOG under Step 14 (the wiring), build it in small pieces on branch `step-14-final-testing` (or a branch per piece if easier), run the free tests, fix, update `docs/REPORT_NOTES.md` and this file's status table, commit, push, open a pull request, wait for green CI, merge.
4. Then write the 30 test clients and answer keys, then the attack and break-it tests. Only after that, ask Mir (with a cost estimate) before any real AI run, and guide him through the real accounts.
