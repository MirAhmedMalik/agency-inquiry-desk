# Wiring notes (for continuing in a new Claude chat)

Read this file first. It replaces pasting the code again.
Last updated: 5 Dec 2026, by Ayan with Claude (free chat, no Claude Code).

## Working rules for the chat
- Ayan works by hand in PowerShell on D:\agency-inquiry-desk, branch step-14-final-testing.
- Give ready-to-paste PowerShell commands for EVERY file change (no manual Notepad edits).
- Ask only for the exact lines needed (Select-String -Context), never whole files.
- Short answers. Nothing is cut or set as a limit without Ayan's OK. We build everything.
- Ayan is on the FREE Claude plan: the 5-hour limit runs out fast. So:
  - No subagents, no web searches, no extra tool calls unless truly needed.
  - Ask for the smallest code excerpts (Select-String -Context, Select-Object -Index), never whole files.
  - Combine work into one paste-able block per piece; avoid back-and-forth.
  - Short answers, no repeated explanations.
  - When the chat gets long, say so and suggest a new chat (this notes file is the handoff;
    append progress to it before stopping).

## Status
- Steps 0-13 done (see docs/PROGRESS_HANDOFF.md). Step 14 started.
- Ayan's laptop: Python 3.13.5, setup.ps1 OK, 370 tests pass (test.ps1, about 2.5 min).
- Venv: .\.venv\Scripts\python.exe. Files use CRLF: write with [IO.File]::WriteAllText + UTF8 no BOM.

## Biggest gap: nothing runs the stages by itself
- services/common.py serve(): each service = A2A web server only (uvicorn), no background loop.
- front_desk/__main__.py: handler is None (receives, does nothing).
- back_office/__main__.py: uses fake_agent.py (replies "FAKE match").
- shared/a2a/messages.py TYPES: 8 types; matching_result fields are loose
  (matches, proposal_data as TextList). Tightening = security change, needs Ayan's OK.
- transport.py: Receiver calls on_accepted(content); inbox.done(id) after success.
  deliver(url, wire) sends. envelope.seal(private_key, message_type, sender, recipient, case_id, body).

## Front Desk pieces that exist (called only by tests today)
- intake/pipeline.py Intake.process_folder(inbox) -> list[Outcome]
  Outcome.status: ignored, quarantined, needs_human, stopped, paused,
  needs_consent, waiting_consent, ready. Mail folder = .eml files.
- coordinator.py Coordinator(intake, cases, agents, small_llm, strong_llm, queue):
  handle(case_id) runs Input Guard + Discovery, puts draft in approval queue;
  queue_consent(case_id); send_draft(number, token, outbox);
  confirm_summary(case_id, new_words) -> bool.
- discovery_case.py CaseFile: state, facts, save, confirm, reopen_after_demo,
  questions_email, summary_email. discovery table status: asking, summary, confirmed, needs_human.
- outbound.py: send(approvals, intake, token, target, text, outbox, attachments) needs token;
  deliver() writes .eml to fake outbox (never overwrites); render(template, case_id).
- client_approval.py ClientApprovals(queue, intake, outbox):
  send_offer(price_token, price_target, message_token, target, text, attachments) needs BOTH;
  send_code(target); confirm(outcome, new_words) -> None/"approved"/reason; is_approved(case, item).

## Back Office pieces that exist
- pipeline.py BackOffice(results, catalog, agents, audit, small_llm, strong_llm):
  risk_check(case, summary, needs), match(case, summary, needs). Results table (versioned).
  NOT joined yet: estimator, pricing, risk check 2, proposal writer, output reviewer.
- srs/flow.py SrsFlow(db, auth, queue): submit, cse_review, request_internal,
  record_internal, record_client, record_qa, qa_signoff, record_ops, ops_signoff,
  owner_decide, can_hand_off, mark_handed_off.
- handoff.py Handoff(flow, queue): build_plan, request_approval, async run(...), welcome_draft.

## Approvals (shared/approval_queue.py, shared/auth/approvals.py)
- queue.add(action, case, item, content, contributors, reasons) -> (number, Target).
- queue.view(session, n) must happen before queue.decide(session, n, seen_hash, approve, reason).
- decide() returns a one-use token. FOUND: the dashboard drops this token, so nothing gets sent.
- No scripted test approver exists yet (spec 26.2 wants one, test mode only).

## LLM / replay
- shared/llm/layer.py: replay mode needs a saved file in data/recordings/<key>.json;
  key = prompt + exact client text. New emails -> MissingRecording.
- 77 recordings exist (Mir's checks only). Full no-key flow needs a one-time "record"
  run with a free Gemini key (Ayan will create one; ask before any run).

## Decisions made by Ayan
1. Do everything; no cuts.
2. Tokens: dashboard parks the token ENCRYPTED in a new "ready_actions" table; the Front Desk
   loop picks it up, uses it once, deletes it (spec Change Log, 4 Dec 2026).

## Plan (pieces, in order)
1. ready_actions table + queue.park/ready/clear + dashboard calls park + Front Desk loop acts
   (drafts via outbound.send, offers via send_offer, Back Office items via approval_result A2A). Tests.
2. Background loops in both services (asyncio.gather next to uvicorn): Front Desk reads mailbox,
   runs coordinator, reads client "yes" and codes; Back Office runs real handler.
3. Real Back Office handler replacing fake_agent: translator, risk1, match, estimator, price,
   risk2, proposal data -> matching_result. Tighten message fields (needs Ayan's OK).
4. Front Desk handler: matching_result -> proposal writer + output reviewer + queue; srs_ready; client_question.
5. SRS path + handoff over A2A. Case states (spec 5.4). Demo reopens Discovery.
6. Scripted test approver (test mode only). Watchdog + reminders on a timer.
7. Then: 30 test clients, attack/break tests, control panel gaps, docs, record run, real accounts.

## Next action
Piece 1. Needed from code: services/dashboard/app.py decide() (lines ~95-140) and dashboard __main__.py.
## Progress (5 Dec 2026, night)
- DONE piece 1: queue.decide() parks the token encrypted in ready_actions; queue.ready()/clear();
  services/front_desk/actions.py act_on_ready() sends approved text drafts once (offers/price stay parked).
- DONE piece 2 (Front Desk side): services/front_desk/loop.py FrontDesk.tick(): read mail, queue consent,
  client code / "yes" / Discovery (failed rounds retried), act_on_ready, send new_case_brief once
  (briefs table). Outcome.new_words added (ready only). Mail: var/<env>/mail/inbox, outbox, processed.
  services/common.py serve(..., background=) runs the loop next to uvicorn. config/front_desk.toml [loop] seconds.
  Tests: tests/services/test_ready_actions.py, test_front_desk_loop.py (stand-in coordinator).
- NEXT: piece 3, the real Back Office handler (replace fake_agent).- DONE piece 3: matching_result tightened (shared/a2a/messages.py ITEM/FLAG/REVIEW patterns, TextList pattern;
  Change Log 5 Dec). shared/a2a/results.py encode/decode items and rows. services/back_office/work.py
  answer_brief() = risk1 + translate/match + estimator + price review + risk2 (budget), saved as results
  "risk2", "estimate", "reply"; repeated brief answered from saved reply. Back Office __main__ uses it.
  Tests: test_a2a_results.py, test_back_office_work.py.
- TODO from piece 3: a Back Office loop that retries inbox messages left "new" after a failure
  (transport keeps them, nothing re-runs them yet). Real handler not yet run with both services live.
- NEXT: piece 4, Front Desk handler for matching_result: rebuild quote (build_quote + verify),
  Demo Guide + solution sheet, Proposal Writer + PDF, Output Reviewer, queue price + offer approvals,
  act_on_ready sends offer via send_offer when BOTH are approved.
## PowerShell helpers (paste at the start of every new PowerShell window)
Patch replaces exact text in a file, keeping its line endings. W writes a whole file.
function Patch($f, $old, $new) {
  $p = (Resolve-Path $f).Path; $t = [IO.File]::ReadAllText($p)
  $nl = if ($t.Contains("`r`n")) { "`r`n" } else { "`n" }
  $o = $old -replace "`r?`n", $nl; $n = $new -replace "`r?`n", $nl
  if (-not $t.Contains($o)) { Write-Host "NOT FOUND in $f" -ForegroundColor Red; return }
  [IO.File]::WriteAllText($p, $t.Replace($o, $n), (New-Object Text.UTF8Encoding $false)); Write-Host "Patched $f" -ForegroundColor Green
}
function W($f, $s) { [IO.File]::WriteAllText((Join-Path (Get-Location) $f), ($s -replace "`r?`n", "`r`n"), (New-Object Text.UTF8Encoding $false)); Write-Host "Wrote $f" -ForegroundColor Green }
Usage: Patch file @'<old text>'@ @'<new text>'@   and   W file @'<content>'@  (here-strings).
Test one file: .\.venv\Scripts\python.exe -m pytest -q --tb=short <file>. Full: scripts\test.ps1 (391 tests now).