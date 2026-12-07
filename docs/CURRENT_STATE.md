# Current state (read this first in a new Claude chat; it replaces WIRING_NOTES.md for handoff)

Last updated: Sat 5 Dec 2026, about 18:45 (Ayan with Claude, free chat, no Claude Code). Full history: docs\WIRING_NOTES.md (49 KB, read only if asked).
Branch step-14-final-testing, last pushed: dashboard restyle + record run batch 2 (see git log -3). 621 tests pass (scripts\test.ps1, about 3 min).

## DEADLINE
Everything is due TUESDAY 8 Dec 2026: code, report, demo, slides, all of it. There is also a proper front end to show the professor:
how the whole system works, and what the output is at each step and at the end. Plan for Sat / Sun / Mon, do not wait for daily quotas.

## Working rules for the chat
- Ayan works by hand in PowerShell on D:\agency-inquiry-desk. Venv: .\.venv\Scripts\python.exe. Files use CRLF, UTF8 no BOM.
- Give ready-to-paste PowerShell for EVERY file change (no Notepad edits). Ayan pastes the Patch / W helpers (bottom of this file) first.
- Ask only for exact lines (Select-String -Context, Select-Object -Index), never whole files. Short answers.
- Nothing is cut or limited without Ayan's OK. We build everything. Changes to security rules or A2A fields need Ayan's OK. Ask before adding anything new (for example a demo page).
- Free Claude plan: no subagents, no web search, one paste-able block per piece. Say so when the chat gets long.
- Before sending a block check: every Patch has its new text on a separate line after '@ @'; every here-string closes with '@ at line start;
  no "else" starts a new line when pasted (use one line or braces on the same line); test helpers that create tables use CREATE TABLE IF NOT EXISTS and are never called twice in one folder.
- Ayan must paste each block ONCE (a Patch applied twice leaves duplicates). Commit blocks only run when tests are green (read the last test lines).
- MONEY AND KEYS: the project must cost 0 USD. Free Gemini tier only. Never billing. Spare quota comes from other Google projects (Ayan's other accounts or teammates' keys).
  The key is in .env and never appears in chat. Never run anything with an LLM key until Ayan says "go". A dry run (no --yes) is always fine.
- All client data is fake. English only (spec: Roman Urdu / Urdu = future work).

## What exists (all in code, tested with stand-ins and replay, NOT yet run live with both services)
- Front Desk loop (services/front_desk/loop.py): reads mail, consent, Input Guard + Discovery, approvals, offers, plain SRS, client questions,
  change offers, scope intake, demo reopen + re-brief, release On hold, follow-up reminders, Watchdog every 60 s, scripted approver (APP_ENV=test only).
- Back Office (services/back_office/): real handler (risk, match, estimate, price), SRS build / rebuild, QA + Ops runner, client questions,
  handoff (request + run), change pricing, retry loop every 30 s.
- A2A: 12 message types (spec section 14.1 and Change Log, section 32). Staff dashboard (services/dashboard): home (Alerts, approval queue), /srs (detail shows rounds, note,
  sign-offs, questions + answers, rejected handoff), /scope, login with phone code. Clients use EMAIL only (no customer app, by design).
  Alerts: shared/alerts.py raise_alert / alert_if_needs_human.
- Demo page for the professor: scripts\build_demo.py builds docs\demo\journey.html (17-step Journey + Results tab) from docs\results
  and data\recordings, no key. Open: Start-Process msedge ([Uri](Resolve-Path docs\demo\journey.html).Path).AbsoluteUri
  (.html opens VS Code on Ayan's PC). Rebuild after every record run: build_demo.py --tests <count>.
- Demo dashboard: scripts\demo_dashboard.py build | start | code <user>. Own folder var\demo (git-ignored), fake staff
  (password fake-demo-password-1), C-1 READY with 5 sign-offs, C-2 waiting in the queue (approve live). The approval does not
  move C-2 on because the Back Office is not running (say so in the demo). Close the dashboard window before a rebuild.
- Case states: shared/case_state.py. Tests: 30 hidden test clients tests/clients/*.json (20 dev, 10 sealed), 57 attack scripts tests/clients/attacks/.

## LLM setup and free limits (seen in AI Studio, 5 Dec)
- gemini-3.8-flash and gemini-3.6-flash: 5 per minute, 20 per day, 250K tokens per minute. gemini-3.5-flash-lite: 15 per minute, 500 per day.
  Real use went above the listed 20 on 3.6, so the dashboard numbers are not exact. Limits belong to a Google project: a spare key needs a different project.
  Daily reset about 1 pm Pakistan time (to be checked). Models: config\settings.toml [llm.models]; fallback order is tried per call; a failing model rests 5 minutes.
- Automatic key switching is NOT written (needs Ayan's OK). To change key: re-run the hidden Read-Host block that rewrites the GEMINI_API_KEY line in .env.
- Modes: replay (no key, uses data\recordings), record (calls the LLM, saves answers), live.

## Record run status (Input Guard + Discovery on the 20 dev clients)
- Runner: scripts\run_dev_clients_check.py. No --yes = dry run. Client ids as arguments pick clients. Finished clients are skipped (resume works).
  Results: docs\results\dev_clients_discovery.json. Prints a "By model" line. Answers come from each client's real_need; no real_need = "I do not know yet".
- Done and pushed (20 of 20): batch 1 (11 clients, 55 calls) and batch 2 on 5 Dec evening (E03 E04 V03 V04 M02 M03 D02 N02 S02, 58 calls).
  0 USD, all unsafe_questions 0. Batch 2 By model: flash-lite 54 ok; 3.8-flash 3 ok + 2 errors (429, ReadTimeout); 3.6-flash 1 ok + 2 errors (429).
  The report must say batch 2 ran almost all on flash-lite.
  Watch: M02 ended needs_human after round 1 (too few usable plain questions, flash-lite). N02 (no_match) 7 of 10 items assumed.
  D02 1 assumed, M03 2 assumed. Fairness pairs: E01/E02 2 vs 3 rounds; V01/V02 1 vs 0 assumed; E03/E04 3 vs 3 rounds (10 vs 8 questions);
  V03/V04 3 vs 2 rounds. Only Input Guard + Discovery were run: the "expected" lines about risk flags, reminders, change requests are NOT yet checked.
- M01-M03 extra requests (change after summary / offer / SRS): decided NOT to simulate before Tuesday. Report lists it as future work.

## Known gaps / warnings
- Back Office __main__ uses FakeGitHub / FakeCalendar: a "finished" handoff creates nothing real. Real GitHub / Calendar / Gmail come last (optional before Tuesday).
- No browser look at the dashboard yet. Flow note is cut at 300 chars. One client reply answers one question (oldest first).
- looks_english needs 25+ words before the ratio check; WATCH telegraphic English of 25+ words.
- Human-held case (on_hold) is released by any client email. Front Desk imports retry from services.back_office (move to shared/ later).
- Change Log entries for change_quote / srs_client_approved / offer_accepted say "for Ayan to review".
- Budgets in test clients are words, not amounts. Not written: public attack list, attacks by a different LLM, plain-code "needs found" score.
- Later stages (matching, pricing, SRS, review agents) are recorded only for the 5 older clients in data\test_clients\dev.toml, not for the 20 dev clients.

## Where we stopped (Sat 5 Dec 2026, about 21:00)
- DONE step 1 (dashboard polish, pushed 89f0a67, 621 tests green): dark amber theme, foldable sections (Mode, Agents, Cost, Security, Feedback), Manage links per row,
  state badges, short times, Log out in top bar, approval page with Approve / Reject at the top and a scrolling SRS box, centred login. Browser-checked: home, /srs, /srs/C-1, /scope, /report, /approval/2, login.
  NOT yet looked at in the browser: /audit (approver may be refused; check with a staff user that has read_audit).
- DONE step 2 (replay check): scripts\run_dev_clients_replay.py, no key, no AI call. 20 of 20 dev clients same as the recorded run. Result: docs\results\dev_clients_replay.json.
- DONE step 3 except slides: docs\RUNBOOK.md (one "TO CHECK" line left: what scripts\run.ps1 starts, ports of Front Desk and Back Office), docs\RISK_REGISTER.md (48 risks, 13 with no proving test), docs\REPORT.md (6 sections; update sections 3, 4, 5 after the live run).
- DONE: scripts\run.ps1 (both services, ports 8701 / 8702) gives accepted / duplicate / rejected in replay mode; the old brief lacked brief_version (fixed). Docs also added: RUNBOOK.md, RISK_REGISTER.md, REPORT.md, REHEARSAL.md.
- DONE: mail intake check in replay mode (no AI): scripts\write_client_mail.py E01 --yes writes the first email into var\dev\mail\inbox; the Front Desk moved it to processed, created C-1 (waiting_consent) and queued the consent notice (approval 1, waiting). Replies go to var\dev\mail\outbox.
- LIVE RUN PLAN (needs "go" and a time after about 1 pm Pakistan time): 1) scripts\reset.py (type dev), 2) set LLM_MODE=live in .env (hidden edit, key never in chat), 3) write_client_mail.py E01 --yes, 4) start Front Desk and Back Office, 5) approve the consent notice on the dashboard, 6) the client "I agree" mail is written by hand as an .eml, then Discovery runs (first AI calls), 7) set LLM_MODE=replay again afterwards.
- DONE (5 Dec night): README updated; docs\policies\ (4 pages); scripts\release_gate.py, free part PASSED (25 of 25 code attacks stopped, repeated email ignored, result in docs\results\release_gate.json). The 32 "agent" attacks, crash recovery and frozen quality numbers need the live run.
- DONE (6 Dec 00:05): /audit and EMERGENCY STOP / Resume browser-checked as owner_a on the demo dashboard (stop turns the pill red, resume turns it green and says agent keys must be issued again). Test added: tests\services\test_kill_recovery.py (622 tests; full run not repeated yet).
- DONE (6 Dec 00:30): dashboard stop / resume redone. Normal state shows only the reason box and EMERGENCY STOP. While the stop is on, a "Resume after stop" link opens a password box with "Resume now" (new route /resume_now: password check first, then resume). A wrong password ends the session on purpose (shared\auth\staff.py reenter_password, audited) and the stop stays on. Placeholders say what each reason is for. 622 tests green.
- DONE (6 Dec): fresh-clone test passed (git clone into D:\fresh-test, setup.ps1, run.ps1, test.ps1 from the README only; Python 3.13.5; 622 passed). Missing deliverables found: diagrams (system, process, threat map), new proposal, literature review, backup and restore section.
- DONE (6 Dec, early): docs\DIAGRAMS.md (system, threat map, process; Mermaid), docs\STANDARDS_MAPPING.md (OWASP LLM Top 10 2025 and NIST AI RMF checked against secondary sources; a 2026 OWASP edition may exist, not checked), docs\QA_CHEAT_SHEET.md, scripts\backup.py and scripts\verify_backup.py (backups\ is git-ignored; 8 files incl. audit.checkpoint; audit chain intact on the copy), runbook section 11 (backup and restore). Latest push 7950f4e.
- DONE (6 Dec, day): docs\AGENT_LIST.md, docs\policies\5 (providers, incidents, retirement; fields sent to the AI listed), runbook sections 12 and 13, docs\GUARDRAIL_TESTS.md (4 gaps accepted as known limits in the report: approved websites, learning step, reveal of instructions, undo), tests\services\test_guardrail_gaps.py (625 tests green), report sections 7 (Assumptions) and 8 (Appendix index), Pakistan law re-checked (still no law; PKCERT advisory Aug 2025 added to the report), docs\PROPOSAL.pdf and docs\LITERATURE_REVIEW.pdf (scripts\make_docs_pdf.py; paper details from memory, open each arXiv number once before submitting; student IDs on the proposal).
- DONE (6 Dec, later): guest Viewer documented (runbook 14), decision log rows 38 to 44 in the spec, docs\REVIEWS.md (one review, 6 Dec), report limits for change control and cleanup, charts (scripts\make_charts.py, docs\demo\shots\chart_*.png), test count 625 everywhere. Latest push 49dea03. Student IDs: Ayan bin Moeen 23I-0124, Mir Ahmed 23I-0142.
- WHERE WE STOPPED (Sun 6 Dec 2026, chat 2 ended here): all no-key writing is done. Branch step-14-final-testing is 64 commits ahead of main, main has nothing the branch lacks (plain merge). A pull request was being opened in the browser (link: github.com/MirAhmedMalik/agency-inquiry-desk/pull/new/step-14-final-testing) so CI runs; DO NOT MERGE until Ayan says. Ask Ayan for the CI result (green, red, or running); if red, ask for the last 30 log lines. CI = setup.ps1 then test.ps1 on windows-latest, Python 3.14, 10-minute limit. Each push re-runs CI while the PR is open.
- NEXT: (1) CI result, (2) "prep" = live-run checklist with dry runs only, (3) "go" from Ayan after about 1 pm Pakistan time = live run, (4) human tests (spec 26.1 item 7, not planned yet), (5) Monday: slides, screenshots, video, build_demo.py --tests 625, final tests, package.
- STILL MISSING: demo video, slides, dashboard screenshots in docs\demo\shots. OWASP 2026 list (optional). Decisions: merge to main (CI never ran on this work), human tests (spec 26.1 item 7). Live run needs "go". After the live run: update REPORT sections 3 to 5, RESULTS.md, rebuild journey.html (build_demo.py --tests 625).
- STILL TO DO without a key: docs\RESULTS.md (cost, security, test tables), AI usage declaration, source list (Ayan must say which sources: OWASP, NIST, Google AI Studio pages, Gemini docs), Q&A cheat sheet, kill-a-service-mid-case check in replay, /audit and emergency stop check as owner_a on the demo dashboard (password fake-demo-password-1).
- NEXT (order decided 5 Dec): step 4 rehearsal script, then step 5 live run (needs "go"), then LAST on Mon 7 Dec: slides (.pptx, about 10, built after the live run), dashboard screenshots, step 6 final tests, push, package.
- Older notes below (about 18:45):
- Pushed: demo page (c79b9a3), demo dashboard (d5897e5), dashboard restyle + record run batch 2 + demo page rebuilt (last commit). 621 tests green.
- Dashboard restyled in services\dashboard\pages.py (STYLE, NAV top bar, login card via page(..., nav=False)). Ayan likes it.
  Not done yet: short times instead of ISO timestamps, coloured state badges (ready green, waiting amber), check /scope /report /audit pages.
- Gotcha: a NEW PowerShell window has no Patch / W helpers. Paste them first, or Patch does nothing ("not recognized").
- Stop old dashboards before starting a new one (port 8703 stays taken), the record run is not touched:
  Get-CimInstance Win32_Process -Filter "Name='python.exe'" | Where-Object { $_.CommandLine -match 'services\.dashboard|demo_dashboard\.py start' } | ForEach-Object { Stop-Process -Id $_.ProcessId -Force }

## Next steps (in order, to the Tuesday deadline). Ayan decided: dashboard looks and step 5 are REQUIRED, not optional.
1. Dashboard polish: short times, state badges, look at every page (/scope, /report, /audit, approval page, login) in the browser.
2. Replay check: the 20 dev clients pass without a key (LLM_MODE=replay). Rebuild demo page: build_demo.py --tests <count>.
3. Documents: runbook, risk register, report (which model ran which client, honest limits), slides. Mostly writing, no LLM.
4. Demo rehearsal script: Journey page (about 5 min), dashboard with live approval of C-2 (about 2 min), Results tab.
5. REQUIRED: live run with both services (Front Desk + Back Office, real LLM, needs "go"), baseline / final / attack runs and release gate
   (spec 26, 29, 30); real accounts (GitHub machine account, Google Calendar, Gmail; free, no billing) to replace FakeGitHub / FakeCalendar.
   Quota: strong models 20 per day per Google project; plan the live run for the time after the daily reset (about 1 pm), use spare keys.
6. Final: tests green, push, package for submission.

## OPEN LIST (checked Sun 6 Dec 2026, about 02:00, against spec 29.1, 29.2, 30, 31). Latest push: 35f837f plus this note.
Writing only, no key:
- Incident handling, approved model providers, retirement plan (spec 21.6, 21.7, 21.15): add to docs\RUNBOOK.md and docs\policies\.
- Agent list with version, owner, live status (spec 21.2). 16 cards exist in docs\agent_cards (demo_guide, discovery, estimator, follow_up, handoff, input_guard, matching, negotiator, ops_review, output_reviewer, proposal_writer, qa_reviewer, requirements_translator, risk_spotter, scope_watcher, srs_writer).
- Guardrail-to-test table (spec 30: every guardrail has a passing test): map spec 19 to test files.
- Report: add an Assumptions section (spec 31: CSE = Customer Support Engineer, invented catalog and past projects, no complete Pakistan data law, inbound email instead of outreach). Add an appendix index (code, test emails, logs, results).
- Re-check Pakistan law (spec 16.4) before the report and viva. docs\DATA_REGISTER.md says automatic cleanup is not built.
- Proposal and literature review (spec 29.1, line 1012): Ayan has not said if the course gives a fixed format. Ask.
- OWASP 2026 list: optional, Ayan opens genai.owasp.org and sends the ten names to update docs\STANDARDS_MAPPING.md.
Needs a decision or a key:
- Merge to main: all work is on step-14-final-testing; ci.yml runs only on pull requests and pushes to main, so CI has probably never run on this work. Ayan decides when.
- Human tests (spec 26.1 item 7).
- Live run (needs "go" and a time after about 1 pm Pakistan time): E01 first, then the 32 agent-layer attacks, baseline, sealed clients, kill a real service. Do NOT press EMERGENCY STOP during a live run (agent keys are cancelled and nothing re-issues them; AgentAuth.issue in shared\auth\agents.py exists but is not wired to the dashboard).
Last (Mon 7 Dec): slides (.pptx, about 10), screenshots in docs\demo\shots, demo video, full tests (625), build_demo.py --tests 625, final push, package.

## HANDOFF (Sun 6 Dec 2026, about 11:30, chat 3 ended here)
- PR #14 (step-14-final-testing to main) is open, NOT merged. CI run #33 on e31c13b was green (7m19s, limit 10 min). Later pushes 7c1bb88, 221d380, 02f0fbe each re-run CI: ask Ayan for the result. If a run says "timed out", it is the 10-minute limit, not a failed test.
- Built this chat: scripts\run_full_flow.py. It starts Front Desk and Back Office itself (APP_ENV=test, LLM_MODE=record) and plays one client by email: first mail, "I agree.", answers from real_need, "Yes, that is right.", returns the OK-code. Dry run by default; --yes needs "go"; --replay uses no key (results in docs\results\full_flow_replay.json); live results go to docs\results\full_flow.json; finished clients are skipped. Mail kinds it does not know are logged as "unhandled": add reply rules for offer, SRS and client-question mails after seeing the real names.
- Replay smoke test result: mail, consent, the "I agree" reply and the Discovery trigger work; it stops at MissingRecording, as expected. var\test was deleted afterwards. Delete it again before the live run: Remove-Item var\test -Recurse -Force
- NOT built (ask Ayan before building): AI judge, runner for the 32 agent attacks, sealed clients, baseline and final runs.
- Dashboard screenshots are DONE and pushed (02f0fbe): docs\demo\shots\dash_01 to dash_09 (11 files). Short times and state badges were already done. dash_06_scope shows "Nothing waiting": retake after the live run. Demo: user approver can open the C-2 approval; owner_a gets "role not allowed" (dash_09, good for the demo).
- NEXT: (1) CI result, (2) after "go" and about 1 pm PKT: python scripts\run_full_flow.py E01 --yes (close the demo dashboard first, no EMERGENCY STOP during the run), read the result, add the missing reply rules, then ask Ayan about the other clients, (3) human tests plan (spec 26.1 item 7; Ayan continues it in the new chat), (4) slides outline later, (5) after the live run: REPORT sections 3 to 5, RESULTS.md, build_demo.py --tests 625, final tests, package.
- Q&A to prepare: the home page shows C-1 as "open" while the SRS list shows "ready" (two different columns; code not checked).

## PowerShell helpers (paste at the start of every new PowerShell window)
function Patch($f, $old, $new) {
  $p = (Resolve-Path $f).Path; $t = [IO.File]::ReadAllText($p)
  $nl = if ($t.Contains("`r`n")) { "`r`n" } else { "`n" }
  $o = $old -replace "`r?`n", $nl; $n = $new -replace "`r?`n", $nl
  if (-not $t.Contains($o)) { Write-Host "NOT FOUND in $f" -ForegroundColor Red; return }
  [IO.File]::WriteAllText($p, $t.Replace($o, $n), (New-Object Text.UTF8Encoding $false)); Write-Host "Patched $f" -ForegroundColor Green
}
function W($f, $s) { [IO.File]::WriteAllText((Join-Path (Get-Location) $f), ($s -replace "`r?`n", "`r`n"), (New-Object Text.UTF8Encoding $false)); Write-Host "Wrote $f" -ForegroundColor Green }
Usage: Patch file @'<old text>'@ @'<new text>'@   and   W file @'<content>'@  (here-strings).
Test one file: .\.venv\Scripts\python.exe -m pytest -q --tb=short <file>. Full: scripts\test.ps1.
## HANDOFF 2 (Sun 6 Dec 2026, about 14:00, chat 4 ended here)
- CI: PR #14 all checks green (13:02). Not merged. Later pushes re-run CI: ask Ayan.
- DONE: docs\HUMAN_TESTS.md (script, observer sheet, results table, fix log; testers = anyone Ayan picks, fake data, no LLM). 8 solution sheet PDFs built from shared\sheets.py into docs\demo\sheets (all checks clean); mock screens redrawn as grey bars kept on one page (f5be27d). Small cosmetic gap: vertical box lines slightly broken.
- DONE: SOL-01 got a numbered item "Work on a mobile phone." (D7) in data\catalog\solutions.toml so matching can prove "works on mobile phones"; sheets re-locked; 625 tests green; pushed 1fb0d9c.
- LIVE RUN E01, run 1 (13:03, 15 AI calls, 3 provider errors, 0 USD): Discovery OK (2 rounds, 7 answers), brief sent. Matching: 6 of 7 covered, R6 "mobile phones" got needs_human because the cited proof was weak (code rule worked as designed) -> alert, no offer. Evidence: var\test_run1_needs_human, docs\results\full_flow_run1_needs_human.json.
- LIVE RUN E01, run 2 (13:48, 20 AI calls, 5 provider errors, 0 USD): cache seeded from data\recordings (197 rows, so Discovery cost 0 calls). Offer made, but accepted=false. BUG: the Front Desk re-sends the same new_case_brief about every 15 s (7 times); the Back Office has no duplicate check, so every copy makes new matching, price and offer versions (v1, v3, v4, v5, v6) and each new code replaces the old one, so the client's "I accept" never matches an open code. Evidence: var\test_run2_resend_bug.
- NEXT: (1) find where the brief is re-sent and why (Front Desk retry) and add a duplicate check by case + brief_version (Ayan OK for code change), add a test; (2) rerun E01 from a clean var\test with cache seeded (steps: move docs\results\full_flow.json aside, Remove-Item var\test, $env:APP_ENV='test'; scripts\init_db.py; seed llm_cache from data\recordings; then run_full_flow.py E01 --yes after "go"); (3) if the quota is out (provider errors, 429), use a key from a different Google project via the hidden Read-Host block; (4) add reply rules for the remaining mail kinds; (5) human tests sessions; (6) REPORT sections 3 to 5, RESULTS.md, build_demo.py --tests <count>, slides (outline approved, NOT built until Ayan says), screenshots, video, full tests, merge, package.
- Uncommitted: data\recordings (9 new files from run 1, plus any from run 2), docs\results\full_flow*.json. Commit only after the rerun is good.
- Sources are already listed in docs\AI_USAGE_AND_SOURCES.md (do not ask Ayan again).
## HANDOFF 3 (Sun 6 Dec 2026, about 17:40)
- CI green on PR #14 (last pushes ceb48d2, d0d1937). Latest push c275f75. Not merged. 628 tests (625 + 3 in tests\services\test_slow_handler.py).
- FIXED: A2A receiver now answers "accepted" at once and works in the background (shared\a2a\transport.py, IN_FLIGHT; retry.py skips in-flight messages). Before, the Front Desk timed out after 10 s and re-sent the brief every 15 s.
- FIXED: SOL-01 has item "Work on a mobile phone." so matching can prove it; sheets re-locked. Mock screens on the sheets redrawn.
- FIXED: prompts\srs_writer.v1.txt now lists the banned test words (code rule had refused "correctly").
- NEW: docs\HUMAN_TESTS.md (script, sheet, fix log; results still to be filled), scripts\signoff_flow.py (test-only: CSE, Approver, client code, QA, Ops sign-offs; resumes var\test; issues a fresh SRS code if needed).
- LIVE RESULT E01: reached handed_off. Evidence folders: var\test_run1_needs_human, var\test_run2_resend_bug (git-ignored). Result files: docs\results\full_flow*.json (full_flow.json still says cse_review: stale).
- KNOWN LIMITS for the report: Back Office uses FakeGitHub / FakeCalendar; SRS code mail says "approve our offer" (shared template, config\templates.toml); sender cap 6 mails per hour blocks a fast scripted client; code limit 3 per document.
- NEXT: (1) Ayan decides: "ok record", "ok wording"; (2) more dev clients live (quota), (3) human tests sessions, (4) REPORT sections 3 to 5, RESULTS.md, build_demo.py --tests 628, (5) slides (outline approved, build only when Ayan says), screenshots, video, full tests, merge, package.## HANDOFF 5 (Sun 6 Dec 2026, evening)
- Latest push ce69f76, 630 tests green. Live (new key, other Google project, 0 USD): E01, E02, D01 reached handed_off (sign-offs by scripts\signoff_flow.py <client> <case>, which now sends the plain SRS itself and records into docs\results\full_flow.json). V01 stopped at matching (R5 phones and computers, R6 role-based access: no catalog proof), a correct stop, no catalog change on purpose.
- FIXED: shared\output_checks.py counted bullet lines as one long sentence (now splits on line breaks, limit unchanged); prompts\srs_writer.v1.txt bans technical words in open questions; [approval_code_srs] template ("requirements document").
- Known limits (in the report): sender cap 6 mails per hour blocked scripted E02 until it cleared; Back Office uses FakeGitHub / FakeCalendar; sign-offs by script; 16 dev clients, 10 sealed clients and the 32 agent attacks not run (listed as future work).
- NEXT: (1) human test sessions: Ayan pastes the observer sheet, results go into docs\HUMAN_TESTS.md; (2) check CI on the last push, then merge PR #14; (3) slides only when Ayan says "build"; (4) screenshots (retake dash_06_scope), demo video, final tests, package.
- HUMAN TESTS CUT by Ayan on Mon 7 Dec 2026: not run, stated in docs\HUMAN_TESTS.md and REPORT section 5. Do not plan sessions again.
## HANDOFF 6 (Mon 7 Dec 2026, afternoon)
- PR #14 is MERGED (main = bbcfbca, then newer commits). Work on main now. CI limit raised to 20 min (ci.yml); CI #53 on main was running when this chat ended: ask Ayan for the result. 630 tests green locally.
- WHAT MUST BE SUBMITTED (Ayan's course): (1) Project proposal: already submitted, nothing to do. (2) Project REPORT in the IEEE template (https://www.ieee.org/conferences/publishing/templates), MAX 6 PAGES. (3) The GitHub link. Slides and the zip are NOT required: probably dropped, decide later, do not build unless Ayan says. The zip exists at D:\agency-inquiry-desk-submission.zip (git archive, 660 files, no secrets). A DEMO VIDEO of the whole project running is still wanted.
- GitHub: the repo is private. Ayan makes it public right before submitting and private again after grading. Give him the exact clicks when he asks.
- DECISIONS: human tests CUT by Ayan (stated in docs\HUMAN_TESTS.md, REPORT section 5, RESULTS.md). All of E01, E02, D01 reached handed_off live (sign-offs by script); V01 stopped at matching (correct stop). 16 dev clients, 10 sealed clients and the 32 agent attacks not run: future work.
- LITERATURE REVIEW: the 7 arXiv papers were opened and checked on 7 Dec (title, first author, year all match). The venue claims (ICLR, NeurIPS, ACL) were not checked one by one.
- NEXT 1 = THE REPORT. Plan: Overleaf (free, no install on the PC), one report.tex with \documentclass[conference]{IEEEtran}, written by Claude from docs\REPORT.md (3356 words) and docs\LITERATURE_REVIEW.md (725 words, becomes the Related Work section). Authors: Ayan bin Moeen 23I-0124, Mir Ahmed 23I-0142. Sections: Abstract, Index Terms, Introduction, Related Work, System Design, Evaluation Method, Results (tables from section 3, charts docs\demo\shots\chart_rounds.png and chart_needs.png, uploaded to Overleaf), Limits, Future Work and Assumptions, Conclusion, References, GitHub link. Ayan wants FULL MARKS and no cut steps, but 6 pages is a hard limit: condense wording, and ASK Ayan before dropping any fact. Ayan uploads report.tex (and the 2 PNGs) to Overleaf, recompiles, checks the page count, downloads the PDF; Claude then gives the commit block (put the PDF in docs\REPORT_IEEE.pdf and report.tex in docs\).
- NEXT 2 = demo video (docs\REHEARSAL.md is the script). NEXT 3 (optional) = retake docs\demo\shots\dash_06_scope. Keep every number in the report equal to the files: 630 tests.
- HOW AYAN WANTS HELP: exact numbered click-by-click steps, one part at a time, nothing vague, no unclear instructions, no extra questions. He gets angry at vague steps.

## HANDOFF 7 (Mon 7 Dec 2026, evening; chat 6 ended here) - THE LAST SECTION, READ THIS
STATE
- main = df0e5cc (report commit, working tree was clean). CI result for df0e5cc: ask Ayan. 630 tests. LLM_MODE=replay in .env. The demo dashboard may still be running (127.0.0.1:8703, own PowerShell window).
- Ayan dictates by voice: messages can contain transcription errors. He gets angry at vague steps. ALL handoff information goes into THIS file (never into a separate message to paste).
- Ayan's choice on Mon evening: try REAL GMAIL FIRST on a new git branch (so main stays as submitted), then clips 3 to 5, then the report fix.

SUBMISSION (what the course needs)
- (1) Proposal: done. (2) IEEE report, max 6 pages: docs\REPORT_IEEE.pdf (5 pages, pushed). (3) GitHub link: https://github.com/MirAhmedMalik/agency-inquiry-desk (private; Ayan makes it public right before submitting and private again after grading; give exact clicks when he asks). Slides and the zip are NOT required (the zip at D:\agency-inquiry-desk-submission.zip is old). A demo video of the whole project is wanted.

REPORT (done)
- Source: docs\report.tex (IEEEtran conference). Overleaf project "AID report" holds report.tex plus chart_rounds.png and chart_needs.png (from docs\demo\shots). Built from docs\REPORT.md and docs\LITERATURE_REVIEW.md, nothing dropped. Sections: Introduction, Related Work, System Design, Evaluation Method, Results (Table I of the 20 clients, live runs, models), Limits, Future Work and Assumptions, Conclusion, Appendix index, 12 references.
- Fixed after Ayan's review: one-line author block, no typewriter font, references in order of first citation, figures cited in the text, a note that live E02 and V01 numbers differ from Table I (separate runs).
- The abstract is bold on purpose: that is the IEEE conference template default. The author block has no university name (Ayan gave none).
- To change the report: edit docs\report.tex; in Overleaf delete the old report.tex, upload the new one, Recompile, check 6 pages or fewer, Download PDF (saved as AID_report.pdf in Downloads); copy it to docs\REPORT_IEEE.pdf and the tex to docs\report.tex; commit and push. Keep docs\REPORT.md in step. A chat with a shell can compile locally (apt-get update; apt-get install texlive-publishers gives IEEEtran).
- TO FIX in ONE batch after the Gmail attempt (it may add recordings): the text "188 recordings" (Evaluation Method and Appendix of report.tex; docs\REPORT.md sections 2 and 8) must become the real count of data\recordings files (241 on 7 Dec; the Journey page already shows 241). The reference venues (ICLR, NeurIPS, ACL) were not checked one by one. The Journey page says "four sign-offs" but C-1 shows 5: probably the internal approval counts two people (CSE and Approver); not checked in code, check before claiming.

REAL GMAIL ON A NEW BRANCH (NEXT 1)
- Steps: (a) git status and confirm main is clean and equals origin; create a branch, for example step-15-gmail; (b) ASK Ayan for a clock time limit. If Gmail does not work by then: stop, leave the branch unmerged, go back to clips 3 to 5 and the report fix, and Gmail stays "future work" as the report already says. (c) Mail today is a FOLDER: the Front Desk reads .eml files from var\<env>\mail\inbox and writes replies to the outbox; scripts\write_client_mail.py writes a test client's first mail. Real Gmail replaces this folder adapter. ASK Ayan for exact excerpts of the mail module first (find it with Select-String for "inbox" and "outbox" in services\front_desk and shared); write no code before seeing it. (d) Setup outside the code, with exact click steps: a NEW Gmail account for the system inbox and a second account as the fake client; Google Cloud project, enable the Gmail API, OAuth consent screen in Testing mode with the accounts added as test users (refresh tokens in Testing mode expire after about 7 days: check), an OAuth desktop client, credentials saved in a git-ignored path and never shown in chat. Free, no billing. (e) Back up the .env line before any edit.
- Rules: nothing that calls the LLM until Ayan says "go". The key is in .env and never in chat (rewrite it with the hidden Read-Host block; spare quota comes from another Google project; daily reset about 1 pm Pakistan time). Do NOT press EMERGENCY STOP during a live run. The sender cap (6 mails per hour) and the code limit (3 per document) can block a fast client. The Back Office still uses FakeGitHub and FakeCalendar.
- If Gmail works: update REPORT (3.5 live runs, Limits "Integrations", Assumptions), RESULTS.md, REPORT.md, rebuild docs\demo\journey.html (scripts\build_demo.py --tests <count>), fix the 188 number, rebuild the Overleaf PDF, push, add a clip 6 showing the real mail round trip. Merge the branch only when CI is green and Ayan says so.

DEMO VIDEO (NEXT 2)
- Tool: Windows Snipping Tool (video icon, New, microphone on, drag over the whole screen, Start; Stop, Save). Files go to Videos\Screen Recordings. It cannot pause, so record short clips and join them later in Clipchamp (free; give click steps then). Play back the newest file: Get-ChildItem "$env:USERPROFILE\Videos\Screen Recordings" | Sort-Object LastWriteTime | Select-Object -Last 1 | ForEach-Object { Start-Process $_.FullName }
- Before recording: close other apps, Do not disturb on, Edge full screen (F11).
- Prepared on 7 Dec: old processes stopped, build_demo.py --tests 630 (journey.html with 17 steps, shows 241 recorded answers), demo_dashboard.py build, dashboard started in its own window: Start-Process powershell -ArgumentList '-NoExit','-Command','cd D:\agency-inquiry-desk; .\.venv\Scripts\python.exe scripts\demo_dashboard.py start'. Users: owner_a, owner_b, cse, approver, qa_lead, ops_lead, viewer; password fake-demo-password-1; phone code: .\.venv\Scripts\python.exe scripts\demo_dashboard.py code <user> (valid about 15 s). To reset after C-2 was approved: stop the old dashboards (the Get-CimInstance command under Gotcha above), demo_dashboard.py build, start again.
- Clip 1 DONE: Journey page, 17 steps (arrow keys, not Play). Claude wrote one short plain-English script per step from the page data.
- Clip 2 DONE: login as approver, home, Agents / Cost / Security, Approval 2 (C-2) Approve, SRS list, C-1 sign-offs, log out. C-2 is now approved.
- Clip 3 TODO: practice the owner_a login once; record: log in as owner_a, reason "demo stop", EMERGENCY STOP (pill red), "Resume after stop", enter the password, "Resume now" (pill green; say resume does not issue new agent keys: known limit), open Audit, then the Results tab of the Journey page in a second Edge tab: 20 clients, 0 unsafe, 3 of 3 attackers stopped; say batch 2 ran almost entirely on the small model, only Input Guard and Discovery ran on the 20 clients, four clients ran live (E01, E02, D01 reached handed_off; V01 stopped at matching, correct). A wrong password in the resume box ends the session on purpose; do the resume within 5 minutes of the login.
- Clip 4 TODO (docs\REHEARSAL.md sections 4 and 5): 57 attack scripts (tests\ test_attack_scripts.py and test_attacks_intake.py), the audit chain test (.\.venv\Scripts\python.exe -m pytest -q tests\shared\test_audit.py), the retry test (tests\services\test_back_office_retry.py).
- Clip 5 TODO: one client played by email through both services: scripts\run_full_flow.py E01 --replay (no key, no AI call; dry run first; close the demo dashboard first; delete var\test first). An early replay smoke test stopped at MissingRecording, so check what it shows before recording; if it stops, show docs\results\full_flow.json and the Journey page instead. Say that the mail is read from a folder, not from Gmail.
- Clip 6 only if real Gmail works. Then join all clips. Last resort: docs\demo\journey.html is a plain file.

ORDER NOW: (1) Gmail branch with a time limit, (2) clips 3 to 5, (3) join the video, (4) the 188 to real count fix, a final check that every number equals the files, rebuild the PDF, push, check CI, (5) make the repo public right before submitting.
