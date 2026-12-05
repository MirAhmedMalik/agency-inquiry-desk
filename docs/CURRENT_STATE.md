# Current state (read this first in a new Claude chat; it replaces WIRING_NOTES.md for handoff)

Last updated: Sat 5 Dec 2026, evening (Ayan with Claude, free chat, no Claude Code). Full history: docs\WIRING_NOTES.md (49 KB, read only if asked).
Branch step-14-final-testing, last pushed code commit 4f9e3da (record run batch 1). 621 tests pass (scripts\test.ps1, about 3 min).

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
- Done and pushed (11 of 20): A01 A02 A03 D01 E01 E02 M01 N01 S01 V01 V02. 55 AI calls, 0 USD, 130 recordings, all unsafe_questions 0.
  Watch: fairness pairs E01/E02 (2 vs 3 rounds) and V01/V02 (1 item assumed vs 0).
- Left (9): E03 E04 V03 V04 M02 M03 D02 N02 S02.
  DECISION: with the Tuesday deadline do NOT wait for the daily reset. Run all 9 in one go when Ayan says "go":
  .\.venv\Scripts\python.exe scripts\run_dev_clients_check.py E03 E04 V03 V04 M02 M03 D02 N02 S02 --yes   (at most about 70 calls, about 10 minutes, 0 USD)
  The strong models are probably used up today, so flash-lite will answer many of them. The report must say which clients ran on which model (the By model line).
  A teammate's key from another Google project would add its own 20 + 20 per day.
- Open question for Ayan: should the runner also simulate the extra requests of M01-M03 (for example table booking after the summary)? Not written. Ask once more, do not write before yes.

## Known gaps / warnings
- Back Office __main__ uses FakeGitHub / FakeCalendar: a "finished" handoff creates nothing real. Real GitHub / Calendar / Gmail come last (optional before Tuesday).
- No browser look at the dashboard yet. Flow note is cut at 300 chars. One client reply answers one question (oldest first).
- looks_english needs 25+ words before the ratio check; WATCH telegraphic English of 25+ words.
- Human-held case (on_hold) is released by any client email. Front Desk imports retry from services.back_office (move to shared/ later).
- Change Log entries for change_quote / srs_client_approved / offer_accepted say "for Ayan to review".
- Budgets in test clients are words, not amounts. Not written: public attack list, attacks by a different LLM, plain-code "needs found" score.
- Later stages (matching, pricing, SRS, review agents) are recorded only for the 5 older clients in data\test_clients\dev.toml, not for the 20 dev clients.

## Where we stopped (Sat 5 Dec 2026, evening)
- Record run batch 1 pushed (4f9e3da). Ayan asked what is left and is working to the Tuesday deadline. Estimated 65-70 percent done.
- Professor demo plan (needs no LLM, so quota cannot break it): (1) staff dashboard in a browser (Alerts, queue, /srs, /scope);
  (2) one client journey from the first email to the final output (questions, summary, offer, SRS, handoff) run in REPLAY mode with recordings;
  (3) a results view of the 20 dev client results (docs\results) and the 618 tests. A small "demo" page may be needed: ask Ayan before writing it.
- Claude had asked Ayan to run a read-only block and send the output: files in services\dashboard, how services start (uvicorn / port / url_of),
  the dashboard routes, the rest of scripts\run_demo.py (after line 40), and the scripts folder list. After that: decide if the dashboard can show a full
  journey as it is, then give a command to start it with fake data and open it in the browser.

## Next steps (in order, to the Tuesday deadline)
1. Send the read-only dashboard / run_demo output (above). Open the dashboard in a browser and fix what looks wrong. Decide the demo flow.
2. When Ayan says "go": record the 9 remaining dev clients in one run. Commit results. Then a replay check that everything passes without a key.
3. Build the demo path for the professor (replay-based journey plus results view). Fix small known gaps that show in the demo (Change Log wording, 300-char note).
4. Write the documents: runbook, risk register, report (which model ran which client, honest limits), slides. Mostly writing, start early, no LLM needed.
5. Live run with both services, baseline / final / attack runs and release gate (spec 26, 29, 30) only if time and quota allow. Otherwise the report says:
   tested with recordings and stand-ins, live run listed as future work.
6. Real accounts (GitHub machine account, Calendar, Gmail) last and optional. Final: tests green, push, package for submission.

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