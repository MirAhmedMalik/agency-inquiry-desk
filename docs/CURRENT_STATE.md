# Current state (read this first in a new Claude chat; it replaces WIRING_NOTES.md for handoff)

Last updated: 5 Dec 2026 (Ayan with Claude, free chat, no Claude Code). Full history: docs\WIRING_NOTES.md (49 KB, read only if asked).
Branch step-14-final-testing, last pushed commit dc8a827 (docs update). 615+ tests pass (scripts\test.ps1, about 4.5 min).

## Working rules for the chat
- Ayan works by hand in PowerShell on D:\agency-inquiry-desk. Venv: .\.venv\Scripts\python.exe. Files use CRLF, UTF8 no BOM.
- Give ready-to-paste PowerShell for EVERY file change (no Notepad edits). Ayan pastes the Patch / W helpers (bottom of this file) first.
- Ask only for exact lines (Select-String -Context, Select-Object -Index), never whole files. Short answers.
- Nothing is cut or limited without Ayan's OK. We build everything. Changes to security rules or A2A fields need Ayan's OK.
- Free Claude plan: no subagents, no web search, one paste-able block per piece. Say so when the chat gets long.
- Before sending a block check: every Patch has its new text on a separate line after '@ @'; every here-string closes with '@ at line start;
  test helpers that create tables use CREATE TABLE IF NOT EXISTS and are never called twice in one folder.
- Ayan must paste each block ONCE (a Patch applied twice leaves duplicates). Commit blocks only run when tests are green.
- Never run anything with an LLM key without asking Ayan first. All client data is fake. English only (spec: Roman Urdu / Urdu = future work).

## What exists (all in code, tested with stand-ins and replay, NOT yet run live with both services)
- Front Desk loop (services/front_desk/loop.py): reads mail, consent, Input Guard + Discovery, approvals, offers, plain SRS, client questions,
  change offers, scope intake, demo reopen + re-brief, release On hold, follow-up reminders, Watchdog every 60 s, scripted approver (APP_ENV=test only).
- Back Office (services/back_office/): real handler (risk, match, estimate, price), SRS build / rebuild, QA + Ops runner, client questions,
  handoff (request + run), change pricing, retry loop every 30 s.
- A2A: 12 message types (spec section 14.1 and Change Log, section 32). Dashboard: home (Alerts, queue), /srs (detail shows rounds, note,
  sign-offs, questions + answers, rejected handoff), /scope. Alerts: shared/alerts.py raise_alert / alert_if_needs_human; every known
  "needs human" place and every intake outcome that needs a person raises an alert.
- Case states: shared/case_state.py (derive / mark / release). Tests: 30 hidden test clients tests/clients/*.json (20 dev, 10 sealed),
  57 attack scripts tests/clients/attacks/, free tests send them through the real Intake (all pass).

## Known gaps / warnings
- Back Office __main__ uses FakeGitHub / FakeCalendar: a "finished" handoff creates nothing real. Wire RealGitHub / RealCalendar before real clients.
- No browser look at the dashboard yet. Flow note is cut at 300 chars. One client reply answers one question (oldest first).
- looks_english now needs 25+ words before the ratio check (fairness fix); WATCH telegraphic English of 25+ words in the record run.
- Human-held case (on_hold) is released by any client email. Front Desk imports retry from services.back_office (move to shared/ later).
- Change Log entries for change_quote / srs_client_approved / offer_accepted say "for Ayan to review".
- Budgets in test clients are words, not amounts. Not written: public attack list, attacks made by a different LLM, runner for the 20 dev clients.

## Where we stopped (5 Dec 2026)
- Docs are done. Ayan is creating the free Gemini key (Google AI Studio, free tier, no billing) and puts it in .env after GEMINI_API_KEY=
  (never in chat). Nothing has run with the key yet. The new chat must NOT run anything with the key until Ayan says "go".
- Claude had asked Ayan to run a read-only block and send the output, so the record run can be estimated: whether .env has the key (value hidden),
  the modes in shared\llm\layer.py (record / replay / live), the LLM limits in config\*.toml, how scripts\run_discovery_check.py asks for --yes,
  and the top of scripts\run_demo.py. After that: work out the number of LLM calls per client, give a cost / free-tier estimate, then write a
  runner for the 20 dev clients with a dry run first.

## Next steps (in order)
1. Docs: STEP_LOG / PROGRESS_HANDOFF / README updated 5 Dec (check if anything is still stale).
2. Ayan creates a free Gemini key (ask before any run); record run of the 20 dev clients; read results.
3. Live run with both services; fix what breaks. Baseline / final runs, attack run, release gate (spec 26, 29, 30).
4. Real accounts last (GitHub machine account, Calendar, Gmail), then runbook, risk register, report, slides.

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