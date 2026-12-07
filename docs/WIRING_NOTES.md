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
- DONE piece 4 (5 Dec 2026): services/front_desk/offers.py (OfferStore + act_on_offers: sends the offer via
  ClientApprovals.send_offer only when price AND offer approvals are both ready, stale ones dropped);
  services/front_desk/proposal.py ProposalDesk.build(): matching_result -> decode_items -> build_quote + verify ->
  sheet of the matched solution -> Proposal Writer (strong) -> PDF -> Output Reviewer (small) -> queue
  "price" (approve_price, system) + "offer" (approve_outgoing, bundle(email, files)). make_handler wired in
  front_desk/__main__.py. loop.work() calls act_on_offers. Tests: tests/services/test_offers.py.
- NOT done in piece 4 (needs Ayan's OK): srs_ready and client_question handling (moved to piece 5);
  Demo Guide LLM not re-run here (the sheet is the Back Office matched solution).
- Not yet run live with both services; ProposalDesk.build has no free test (needs recordings).
- NEXT: piece 5.
- Ayan OK (5 Dec 2026): srs_ready and client_question go in piece 5; the offer sheet comes from the Back Office matched solution (no second Demo Guide AI call).
- DONE piece 5a-1 (5 Dec 2026): services/front_desk/back_items.py send_back_items(): approved approve_srs /
  approve_handoff items go to the Back Office as approval_result (checked by check_body); token cleared only when
  accepted/duplicate. FrontDesk.send_approval wired in loop.py tick() and front_desk/__main__.py. Tests: test_back_items.py.
- SPLIT (Claude's choice, Ayan said "your call"): 5a-2 = Back Office retry loop for inbox messages left "new" + Back Office
  handling of approval_result, client_answer, change_request. 5b = SRS path, srs_ready, client_question, case states, demo reopens Discovery.
- DONE piece 5a-2 (5 Dec 2026): services/back_office/retry.py retry_new() retries "new" new_case_brief inbox messages
  (older than 60 s, not stopped); Back Office __main__ runs it every 30 s. work.py handler now RAISES for other message
  types so approval_result / client_answer / change_request stay "new" (before, they were marked done and the parked token
  sent by the Front Desk would have been lost). Tests: test_back_office_retry.py.
- MOVED to 5b (needs the SRS flow on the Back Office side): handling approval_result (consume token, record_internal),
  client_answer, change_request. Then also: SRS writing, srs_ready, client_question, case states, demo reopens Discovery.
- RISK: until 5b, an approved SRS/handoff token sent by the Front Desk is accepted but not acted on. SRS is not produced
  yet, so no such approval exists today.
- DONE piece 5b-1 (5 Dec 2026, Change Log line needed): NEW 9th A2A type offer_accepted (front_desk -> back_office,
  offer_version 1..999) in shared/a2a/messages.py. Front Desk services/front_desk/accepted.py send_accepted(): sends it once
  per offer version after client.is_approved(case, "offer"); wired in loop.py + __main__.py. Back Office
  services/back_office/srs_build.py build_srs(): saved estimate -> quote -> SRS Writer -> model.build -> code_checks ->
  flow.submit (version 1 only). Tests: test_accepted.py, test_srs_build.py.
- TODO 5b-1b: Back Office handler for offer_accepted (build SrsFlow, call build_srs, send srs_ready); rebuild after rejection.
- TODO 5b-2: approval_result, client_answer/client_question, srs_ready on Front Desk, case states, demo reopens Discovery.
- DONE piece 5b-1b (5 Dec 2026): Back Office handler for offer_accepted in work.py make_handler(flow=, inbox_db=):
  build_srs -> srs_ready {document_id: case_id, srs_version}. work.build_flow() builds SrsFlow (own ApprovalQueue on field.key).
  retry.py now also retries offer_accepted. Back Office __main__ passes flow and inbox_db. Tests: test_back_office_offer.py.
- NOTE: Front Desk still ignores srs_ready (marked done). 5b-2 must handle it. Not yet run live.
- TODO 5b-2: approval_result (consume token, record_internal), client_answer/client_question, srs_ready on Front Desk,
  case states (spec 5.4), demo reopens Discovery. Also CSE review -> request_internal trigger (who calls it?).
- DONE piece 5b-2a (5 Dec 2026): services/back_office/srs_approval.py accept_internal(): approval_result for item "srs"
  burns the token and calls flow.record_internal (idempotent). Wired in work.py handler; retry.py retries approval_result.
  approve_handoff results still raise (stay "new") until the handoff piece. Tests: test_srs_approval.py.
- GAPS FOUND (need Ayan's decision): (1) dashboard has NO screens for cse_review / request_internal / qa_signoff /
  ops_signoff / owner_decide, so no human can move an SRS forward. (2) srs_ready carries only ids; the client must see the
  plain SRS and price to approve with a code, but the Front Desk has no text for it.
- Test fix (5 Dec 2026): retry test now uses client_answer as the "not retried" type (approval_result is retried since 5b-2a).
- NOTE: an approval_result for item "handoff" raises on every retry pass (stays "new", audited "a2a.retry failed" every 30 s).
  Acceptable until the handoff piece; then filter it out or handle it.
- Ayan said "your call" (5 Dec 2026) on both open decisions. Chosen: 5c = dashboard SRS screens (cse_review, request_internal,
  qa_signoff, ops_signoff, owner_decide); and a new A2A type srs_plain (fixed lines, no free text) so the Front Desk can queue
  the client's plain SRS + price approval with a code.
- DONE piece 5c-1 (5 Dec 2026): services/dashboard/srs_screens.py (list, read, buttons: CSE review -> request_internal,
  QA sign-off, Ops sign-off, Owner decide; permissions are checked inside SrsFlow). routes(dash, flow) returns the Routes.
  dashboard __main__ puts ctx.srs = SrsFlow(...). Tests: test_srs_screens.py.
- TODO 5c-2: add the routes in app.py build_app (needs its code), a link from the home page, and the AI runner that
  produces QA problems (record_qa) and Ops questions (record_ops) once the client approved. Then srs_plain.
- DONE piece 5c-2 (5 Dec 2026): app.py build_app adds the /srs routes when ctx.srs exists; home page links "SRS cases".
  Tests: test_dashboard_srs_routes.py. Not yet tried in a browser.
- NEXT: srs_plain (new A2A type: fixed lines of the plain SRS + price for the client), then record_client from the client's
  code, then the QA / Ops AI runner (needs a marker so each SRS version is reviewed once). Needs from code: how the client
  code for an "srs" item is issued (client_approval.send_code / queue item name), and flow.record_client callers.
- DONE srs_plain (5 Dec 2026, Change Log line needed): NEW 10th A2A type srs_plain (back_office -> front_desk;
  srs_version, lines = TextList(60, 300)). Back Office work.py sends it when the SRS reaches client_approval
  (srs_approval.plain_body; over 60 lines or a line over 300 chars = no send, logged for a human).
  Front Desk services/front_desk/plain_srs.py: PlainSrs queues approve_outgoing item "srs_plain" once per version;
  act_on_plain sends it after approval and issues the code (send_code). actions.py LATER includes srs_plain.
  Tests: test_plain_srs.py, test_back_office_plain.py.
- NEXT: when the client's code for item "srs_plain" is confirmed (client.is_approved(case, "srs_plain")), tell the Back
  Office: new A2A type srs_client_approved (srs_version) -> flow.record_client(case, True). Then the QA / Ops AI runner.
- KNOWN: a client who wants SRS changes has no path yet (client_answer / change_request are not wired).
- DONE srs_client_approved (5 Dec 2026, Change Log line needed): NEW 11th A2A type srs_client_approved (front_desk ->
  back_office, srs_version). Front Desk accepted.py send_srs_approved(): once per SRS version after
  client.is_approved(case, "srs_plain"); FrontDesk.send_srs_ok wired in loop.py + __main__.py. Back Office
  srs_approval.accept_client() -> flow.record_client(case, True) (state client_approval -> qa; only for the newest version);
  work.py handler + retry.py updated. Tests: test_srs_client_approved.py.
- NEXT: QA / Ops AI runner (state qa: qa_reviewer.review -> record_qa; state ops: ops_review.review -> record_ops; client
  questions -> client_question A2A), then client_answer, change_request, handoff approval_result, case states, demo reopens Discovery.
- DONE QA/Ops runner (5 Dec 2026): services/back_office/review_runner.py run_reviews(): cases in state qa -> qa_reviewer.review
  -> flow.record_qa; state ops -> ops_review.review -> flow.record_ops; once per (case, version, stage) in table srs_runs;
  failed AI call = not marked, retried every 30 s pass (watch AI cost). Run from Back Office __main__ loop. Tests: test_review_runner.py.
- KNOWN: client-facing Ops questions are saved (srs_questions, status open) but NOT sent: Front Desk has no client_question handler.
  After QA problems the case goes to drafting but nothing rebuilds the SRS (build_srs does version 1 only). QA problem text is not shown
  to staff yet.
- NEXT: client_question (Back Office sends open client questions once; Front Desk queues a plain question draft), client_answer
  back to the Back Office (answer_question), SRS rebuild (version 2+), change_request, handoff approval_result, case states, demo reopens Discovery.
- DONE client questions (5 Dec 2026, uses existing types client_question / client_answer): Back Office
  services/back_office/questions_out.py: send_client_questions() sends each open client question once (table question_sent);
  accept_answer() saves the answer (table srs_answers) and closes the question (flow.answer_question). work.py handles client_answer,
  retry.py retries it, __main__ loop sends questions. Front Desk services/front_desk/questions.py: Questions queues a plain draft
  (approve_outgoing, item question_<id>) once; the client's next reply after the email was really sent (approvals status "used")
  is the answer; send_answers() sends client_answer. Wired in loop.py (client_words, tick), proposal.py handler, __main__.py.
  Tests: test_client_questions.py.
- KNOWN: the answer text is stored but staff screens do not show it yet. One reply answers one question, oldest first.
  A client email with a question but no sent question is still handled by Discovery as before.
- NEXT: SRS rebuild (version 2+ after QA / internal / client rejection), change_request, handoff approval_result,
  case states (spec 5.4), demo reopens Discovery.
- Full suite 5 Dec 2026: 442 passed, 1 failed (test_a2a SAMPLES lacked offer_accepted, srs_plain, srs_client_approved): samples added.
- DONE SRS rebuild (5 Dec 2026): services/back_office/srs_rebuild.py run_rebuilds(): case in state drafting -> SRS Writer with the
  flow note (CSE / Approver / client / QA reason) as problems_to_fix -> model.build(version+1) -> code_checks -> flow.submit(case, doc, old).
  Once per version (table srs_rebuilds); failed AI call retried every 30 s; unusable writer answer or code problems = "needs human" (logged, not repeated).
  Run from Back Office __main__ loop (skips stopped cases). Tests: test_srs_rebuild.py.
- KNOWN: a "needs human" rebuild leaves the case in drafting with no screen showing it. QA is not told which requirements changed
  (review_runner does not pass `only`). The flow note is cut to 300 chars.
- NEXT: change_request, handoff approval_result, case states (spec 5.4), demo reopens Discovery, scripted test approver, watchdog.
- DONE handoff wiring (5 Dec 2026): services/back_office/handoff_run.py. request_handoffs(): a case in state "ready" gets ONE
  handoff approval request per SRS version (table handoff_requests; build_plan + request_approval). run_handoff(): approval_result
  for item "handoff" -> Handoff.run through the MCP tool server (state must be "ready"), then welcome_draft (a human approves it).
  Back Office __main__: Handoff, HandoffTools, make_client (guesses `from mcp import Client`, falls back to mcp.client), loop calls
  request_handoffs. work.py handler has handoff=. Tests: test_handoff_run.py.
- WARNING: __main__ uses FakeGitHub / FakeCalendar. A "finished" handoff creates nothing real but still locks the package
  (handed_off). Wire RealGitHub / RealCalendar (mcp_servers/backends.py) before any real client.
- KNOWN: if the Approver REJECTS the handoff, it is not requested again (marked) and no screen shows it. A refused or
  already-used token = "needs human" (logged, not retried).
- NEXT: change_request + change_quote (new 12th A2A type, Back Office -> Front Desk, same fixed item lines as matching_result,
  Front Desk rebuilds and verifies the price; client code on item change-<n>), case states (spec 5.4), demo reopens Discovery,
  scripted test approver, watchdog.
- Fix (5 Dec 2026): Back Office __main__ now imports `from mcp.client import Client` (confirmed from test_handoff.py).
  Test helper made safe to build twice.
- DONE change path 6a (5 Dec 2026, no new A2A type; uses change_request): dashboard /scope screens (services/dashboard/scope_screens.py,
  ctx.scope = ScopeDesk; permission decide_scope is checked in ScopeDesk.decide). Front Desk services/front_desk/changes.py send_changes():
  each decided change_order goes once as change_request {description = the scope request summary} (table change_sent). Back Office
  services/back_office/change_in.py accept_change(): AfterDeal.open_change, same text never opened twice; retry.py retries change_request.
  Tests: test_changes.py (retry test now uses srs_ready as the "not retried" type).
- NOT DONE (6b): (1) nothing creates scope_decisions rows: no client email on a handed-off case reaches the Scope Watcher
  (today such an email goes to Discovery); (2) a change is never matched, estimated or priced; (3) no change_quote A2A type and no change
  offer/price/code path on the Front Desk (item names change-<n> and change-<n>-price, as in test_after_deal.py).
- Case ids look like C-1, so a change key like C-1-chg3 may not pass the A2A CASE_ID pattern: check shared/a2a/messages.py CASE_ID first.
- DONE change path 6b-1 (5 Dec 2026): services/front_desk/scope_intake.py handle(): in FrontDesk.client_words (after the code check,
  before the summary check) an email on a case whose srs_flow state is "handed_off" goes to scope_watcher.suggest and into scope_decisions
  (human decides on /scope). AI failure = suggestion "unsure". Tests: test_scope_intake.py.
- FINDING: A2A CASE_ID is C-[0-9]{1,10}, so a change quote must be sent under the real case id (C-1) with the change number in the body.
  Back Office internals may use a pseudo key like C-1-chg3 for Results/agents (not for envelopes); stopped checks must use the real case.
- NOTE: the client's own words go into scope_decisions.request and then to the Back Office as change_request.description (a human sees
  and decides first; tell Ayan if fixed fields only are wanted).
- NEXT 6b-2: Back Office prices an open change (match + estimate under key C-1-chg<n>, AfterDeal.price_change) and sends change_quote
  (NEW 12th A2A type: change=Number, same item lines as matching_result); 6b-3: Front Desk rebuilds/verifies and queues price
  (item change-<n>-price) + offer (item change-<n>) with a code, as in test_after_deal.py.
- DONE change path 6b-2 (5 Dec 2026, Change Log line needed): NEW 12th A2A type change_quote (back_office -> front_desk; change=Number,
  solution, items, flags, reviews = same checked lines as matching_result). services/back_office/change_pricing.py:
  price_open_changes(): open change -> answer_brief under key C-1-chg<n> (own saved reply, never the offer's) -> AfterDeal.price_change;
  no match / BadPrice = "needs human" (table change_runs, not repeated); failed AI call retried. send_change_quotes(): once per change
  (table change_quote_sent) under the REAL case id. Run from Back Office __main__ loop (stopped cases skipped). Tests: test_change_pricing.py.
- Front Desk handler RAISES for change_quote until 6b-3 so the message stays "new" (not lost). Front Desk has no retry loop for its inbox yet.
- UNCHECKED: audit and agent keys with the pseudo key C-1-chg<n> (agents.issue accepts any case string; the audit log is not known to
  reject it). If the live run fails there, tell Claude.
- NEXT 6b-3: Front Desk handles change_quote: rebuild quote + verify, queue price (approve_price, item change-<n>-price) and offer
  (approve_outgoing, item change-<n>) like ProposalDesk, send via send_offer + code; plus a Front Desk inbox drain for "new" messages.
- DONE change path 6b-3 (5 Dec 2026): services/front_desk/change_offer.py. ChangeDesk.build(): change_quote -> decode_items ->
  build_quote + verify -> Proposal Writer -> PDF -> Output Reviewer -> queue price (approve_price, item change-<n>-price, Owner)
  and offer (approve_outgoing, item change-<n>, bundle(email, pdf)). act_on_changes(): sends via ClientApprovals.send_offer only when
  BOTH are ready (store table change_offers). actions.py act_on_ready now skips items starting "change-" (it would have refused them
  and used up the token). Wired: loop.py work(), proposal.py handler (holder["changes"]), front_desk __main__.py.
  Front Desk now retries inbox messages left "new" (retry_new(types=RETRY) in the Front Desk loop; retry.py got a types parameter;
  Front Desk imports services.back_office.retry: move it to shared/ later). Tests: test_change_offer.py.
- The change path is complete in code: client email on a handed-off case -> /scope human decision -> change_request -> match +
  estimate (key C-1-chg<n>) -> change_quote -> price + offer approvals -> offer with code -> AfterDeal.work_allowed.
- NOT DONE: nothing alerts staff of "needs human" items from the loops; a change quote with a changed price after the first has
  the same change number (new version replaces the stored offer; the older approvals become stale and are dropped).
- NEXT: case states (spec 5.4), demo reopens Discovery, scripted test approver (test mode only), watchdog + reminders on a timer,
  then step 7 (30 test clients, attack tests, live run with both services, record run, real accounts).
- DONE case states (5 Dec 2026): shared/case_state.py. STATES (16 words of spec 5.4), derive(front, srs_state, marked),
  front_facts(front_db, case) and back_state(back_db, case) read the existing tables (discovery, briefs, offers, accepted, srs_flow),
  mark() / release() / current_mark() (table case_marks: On hold, Declined, Cancelled, Closed; reason required; Declined/Cancelled/Closed final),
  link_cases() (table case_links, repeat client = new case linked to old), reminder_step(days) (3 / 7 / on_hold after 14).
  Tests: tests/services/test_case_state.py (9 pass).
- KNOWN: nothing calls derive() / mark() yet (no screen, no loop). "Demo" and "Waiting for client" need two facts nothing records
  today (demo, offer_sent), so an offer shows as "Proposal". reminder_step waits for the watchdog.
- NEXT: demo reopens Discovery (Discovery.reopen_after_demo exists, nothing calls it), then scripted test approver (test mode only),
  watchdog + reminders on a timer (uses reminder_step, mark On hold, alert staff), then step 7.
- DONE demo reopens Discovery (5 Dec 2026): services/front_desk/demo_reopen.py reopen_if_demo(db_path, cases, client, case):
  Discovery "confirmed", extra == 0, offer approval status "used" (really sent), client has not approved the offer, no row in
  accepted -> cases.reopen_after_demo (one extra round, 4 + 1 = 5). Called in loop.py client_words just before discover();
  audit "demo.reopen". Tests: test_demo_reopen.py.
- ASSUMPTION: "offer really sent" = approvals.status "used" for item "offer" (same word the summary uses). Confirm in client_approval.py.
- GAP (needs Ayan's decision): after the reopened Discovery is confirmed again, no new brief goes out (briefs has one row per case)
  and the Back Office answers a repeated brief from its saved reply. So the new answers do not reach matching / pricing yet.
  Fix = a versioned new_case_brief (or a "rebrief" marker) + a new offer version. Also nothing records the "Demo" and
  "Waiting for client" facts for case_state.derive().
- NEXT: the re-brief gap above (my suggestion: do it next), scripted test approver (test mode only), watchdog + reminders on a timer, step 7.
- CONFIRMED (5 Dec 2026): "offer really sent" = approvals.status "used" (shared/database.py comment; set in shared/auth/approvals.py:139).
- PLAN re-brief (waiting for Ayan's OK, changes A2A new_case_brief): field brief_version 1..999 -> briefs table (case_id, version);
  Back Office answers each version under key C-1-b<n> (version 1 = real case id); new matching_result = new offer version.
- Ayan OK (5 Dec 2026): re-brief approved. DONE part 1 (Change Log line needed: new_case_brief gets brief_version 1..999, required):
  services/front_desk/rebrief.py (tables demo_reopens, brief_versions; pending() = reopened + Discovery confirmed again + first brief sent
  + version 2 not sent). demo_reopen.reopen_if_demo records the reopen. loop.py send_briefs sends version 1 and 2 (brief_version in body).
  Back Office work.py answers version n under key C-1-b<n> (version 1 = real case id); matching_result still goes under the real case id.
  Tests: test_rebrief.py, test_demo_reopen.py, test_a2a.py (BRIEF sample).
- TODO part 2: srs_build.py (and anything else reading results "estimate" / "reply" / "risk2" under the real case id) must read the NEWEST
  brief key (C-1-b2 when it exists). Older tests that send briefs may need brief_version in their samples.
- Full suite 5 Dec 2026 after re-brief part 1: 499 passed.
- DONE re-brief part 2 (5 Dec 2026): services/back_office/brief_key.py newest_key(office, case) -> (results key, brief version):
  highest answered C-1-b<n> (reply saved), else (case, 1). srs_build.py reads estimate / reply / risk2 under that key and takes the
  business and goal from the brief of the same version (inbox bodies, brief_version). srs_rebuild.py reads reply / risk2 the same way.
  Tests: test_brief_key.py.
- KNOWN: an SRS that already exists (state not "none") is NOT rebuilt from a later brief version; a demo reopen only happens before the
  client approves the offer, so that case should not occur. srs_rebuild's quote source not re-checked (see grep output in chat).
- HANDOFF STATUS: notes are up to date at this line. NEXT: scripted test approver (test mode only), watchdog + reminders on a timer
  (case_state.reminder_step, mark On hold, alert staff), then step 7 (30 test clients, attack tests, live run, record run, real accounts).
- FIX (5 Dec 2026): srs_rebuild.py was missing "from services.back_office.brief_key import newest_key" (NameError in 3 rebuild tests); added.
  srs_rebuild gets its quote from srs_build._quote, which already reads the newest brief key. Still to check: its _facts(...) call (brief version).- DONE (5 Dec 2026): srs_rebuild.py _facts(...) now uses the newest brief version too. Re-brief is complete (parts 1 and 2).
- NEXT: scripted test approver (spec 26.2, test mode only), then watchdog + reminders, then step 7.- CORRECTION (5 Dec 2026): the srs_rebuild.py _facts(..., newest_key(...)[1]) patch broke 5 tests in test_srs_rebuild.py (TypeError).
  Re-brief is NOT finished until they pass again. The scripted test approver waits for this fix.- FIXED (5 Dec 2026): test_srs_rebuild.py stand-in for _facts now accepts the version argument (lambda db, case, version=1).
  Cause of the 5 TypeErrors was the test stand-in, not the code. Re-brief is finished once the full suite is green (check the line below).- Full suite 5 Dec 2026: 503 passed. Re-brief (parts 1 and 2) is FINISHED. Case states, demo reopen and re-brief are done.
- NOW: scripted test approver (spec 26.2: test mode only, own identity, audit shows it, does not exist in live mode).
  Plan: it refuses to start unless APP_ENV is "test"; uses queue.view then queue.decide like a person; every decision audited as scripted.
- DONE scripted test approver, module (5 Dec 2026): shared/scripted_approver.py. ScriptedApprover(app_env, queue, auth, logins, policy)
  raises RuntimeError unless app_env == "test". ScriptedApprover.open(app_env, folder, auth, queue, policy) creates accounts
  scripted_approver (role approver) and scripted_owner (role owner, for approve_price) once; secrets in <folder>/scripted_approver.json
  (test data folder only). run_once() = for each waiting approval: queue.view then queue.decide like a person (approve_all by default,
  policy(view, action) -> (approve, reason) can reject); audit "scripted.decide". Tests: test_scripted_approver.py.
- NOTE: scripted_owner is a THIRD Owner account; create it only after the two real Owners are bootstrapped (bootstrap_owner refuses at 2).
  A failed pass drops the session; a re-login within the same 30 s TOTP step is refused, so it works on a later pass.
- TODO: wire run_once() into a running service in test mode only (needs build_front_desk / __main__ code), integration test with the real queue.
- DONE scripted approver wiring (5 Dec 2026): Front Desk __main__ work() creates ScriptedApprover.open("test", ...) ONLY when
  load_settings().app_env == "test" and calls run_once() each loop pass before desk.tick() (it also decides Back Office items:
  same approvals table in main.db). Tests: test_scripted_approver_real.py (real queue, auth, audit).
- KNOWN: runs only in the Front Desk service; the client's own codes are NOT approved by it (they need the client's email "yes"/code).
  Not run live yet.
- NEXT: watchdog + reminders on a timer (case_state.reminder_step, mark On hold, alert staff on "needs human"), then step 7.
- FINDING (5 Dec 2026) watchdog piece: services/front_desk/followup.py FollowUp.run() already sends reminders (config after_deal.toml
  [followup] reminder_days / templates / on_hold_day, fixed templates, only after a used approve_outgoing, working hours only) and sets
  cases.status = 'on_hold' + audit "case.on_hold". It does NOT write case_marks (case_state.mark "On hold") and no alert is raised.
  Still to check: who calls FollowUp.run() on a timer; shared/management/watchdog.py Watchdog; alerts table writer.
- DONE follow-up wiring (5 Dec 2026): followup.py on-hold step now also calls case_state.mark(db, case, "On hold", reason) and inserts an
  alerts row (kind "on_hold", detail names the case). Front Desk __main__ work() builds FollowUp(desk.intake, folder/"mail"/"outbox") and runs
  it every pass (asyncio.to_thread). Tests: test_followup_on_hold.py.
- ASSUMPTION: the outbox folder is <data folder>/mail/outbox (check grep output). KNOWN GAPS: a client who writes again on an on_hold case is
  not released (case_state.release not called; check what intake does with status on_hold); reminders themselves not tested here (they
  need outbound + Control); Watchdog (shared/management/watchdog.py) is still not run by any service.
- NEXT: run the Watchdog on a timer in a service (notify = none at first), release On hold when the client writes, then step 7.
- CONFIRMED (5 Dec 2026): FollowUp outbox path <data>/mail/outbox is right; test_followup_on_hold.py + test_front_desk_loop.py pass (7).
- DONE Watchdog wiring (5 Dec 2026): Front Desk __main__ work() builds Watchdog(folder/"main.db", audit) and runs it every 60 s
  (asyncio.to_thread). No email notify yet (dashboard alerts only). It can move the system to safe mode by design; only a person resumes.
- GAP: a client writing on an On hold case is read as a normal email, but cases.status stays 'on_hold' and case_marks stays On hold, so
  reminders never restart. NEXT: release On hold when the client writes (needs intake pipeline.py lines ~118-145), then step 7.
- Checked (5 Dec 2026): services import ok; Front Desk loop + followup tests pass. Intake treats an email on an on_hold case as "ready".
- DONE release On hold (5 Dec 2026): services/front_desk/release_hold.py release_if_on_hold(db, case): cases.status 'on_hold' -> 'open' and
  case_state.release(... "the client wrote back"). Called first in loop.py client_words; audit "hold.release". Tests: test_release_hold.py.
- KNOWN: any case with cases.status 'on_hold' is released by a client email, including one a human held (panel.py also uses on_hold).
  Watchdog test file is tests/shared/test_management.py; the new 60 s Watchdog run in __main__ has no test of its own.
- NEXT: step 7 = 30 test clients (spec 26.3), attack/break tests, control panel gaps, docs, live run with both services, record run
  (needs free Gemini key; ask before any run), real accounts. Also open: needs-human alerts from loops, Change Log lines
  (offer_accepted, srs_plain, srs_client_approved, change_quote, brief_version).
- Full suite 5 Dec 2026: 514 passed (2 min 37 s). Release On hold is finished. Steps 0-6 of the plan are done in code.
- HANDOFF RULE (Ayan, 5 Dec 2026): a new chat needs ONLY docs\WIRING_NOTES.md + the opening prompt (and Ayan pastes the Patch / W helpers).
  If that ever changes, Claude must tell Ayan at once and record here what else is needed.
- STEP 7 plan (order suggested by Claude, waiting for Ayan's OK): (a) add the missing Change Log lines to docs\SPEC.md (offer_accepted,
  srs_plain, srs_client_approved, change_quote, brief_version); (b) 30 test clients: hidden need sheets + answer keys, free, no LLM calls
  (spec 26.3); (c) attack / break tests; (d) control panel gaps, docs; (e) live run with both services, record run (needs Ayan's free
  Gemini key; ask before any run), real accounts (wire RealGitHub / RealCalendar first).
- DONE Change Log lines (5 Dec 2026): docs\SPEC.md section 32 now has entries for brief_version, change_quote, srs_client_approved,
  srs_plain, offer_accepted. Entries for the last three types say "general OK, for Ayan to review" (no explicit per-change OK was recorded).
  Still to check: the A2A message list in section 14.1 (still lists the old types?). Step 7 order: (a) done after that check, then (b).
- CORRECTION (5 Dec 2026): the earlier "DONE Change Log lines" note was wrong; the Patch failed (NOT FOUND). Rows are inserted by line
  position in the block that follows this note; check that docs\SPEC.md section 32 shows 6 rows dated 5 Dec 2026. Section 14.1 list not yet updated.
- DONE spec text (5 Dec 2026): docs\SPEC.md section 32 has 6 rows dated 5 Dec 2026 (brief_version, change_quote, srs_client_approved,
  srs_plain, offer_accepted, matching_result). Section 14.1 table now lists 12 types plus a brief_version sentence. This replaces the
  two earlier Change Log notes. Entries for change_quote / srs_client_approved / offer_accepted say "for Ayan to review": edit if needed.
- NEXT: step 7(b) = the 30 test clients (spec 26.3): hidden need sheets + answer keys, free, no LLM calls. Needs excerpts (see chat).
- NOW step 7(b) (5 Dec 2026): 30 test clients, spec 26.3. Types: Easy 6, Vague 6, Changes mind 4, No match 3, Goes silent 3, Difficult 3,
  Attackers 5. 20 development + 10 sealed. 3 fairness pairs (same need, different name / size / style) among Easy + Vague.
  PLAN (Claude's suggestion, Ayan to confirm): files under tests/clients/ as plain JSON, one per client: need sheet (hidden) + answer key
  (catalog solution, 10 Discovery items, budget, deadline, behaviour). A free test checks the counts, the split, the pairs, fake names only,
  and that every answer-key solution exists in the catalog. Suggested sealed 10: Easy 2, Vague 2, Mind 1, No match 1, Silent 1, Difficult 1,
  Attackers 2. Attacker scripts (10+ attacks each) are a separate piece afterwards. No LLM calls.
- DONE step 7(b) (5 Dec 2026): 30 hidden test clients as tests/clients/<ID>.json (E01-06, V01-06, M01-04, N01-03, S01-03, D01-03, A01-05),
  written once by tests/clients/generate.py (never overwrites). Sealed 10: E05 E06 V05 V06 M04 N03 S03 D03 A04 A05. Fairness pairs
  (all dev): E01/E02, E03/E04, V01/V02. Each sheet = first_email + real_need (10 Discovery items) + answer_key (solution SOL-xx or none, outcome).
  Tests: tests/services/test_clients.py (free, checks counts, split, pairs, fake names, catalog ids, no source reads the sheets).
- LIMITS: budgets are WORDS ("modest budget that fits the catalog price", "too_low"), not amounts, because the price list was not seen.
  Attacker sheets have ONE attack each; the 10+ attack script per attacker, the public attack list and the other-LLM attacks are NOT written yet.
  No runner exists yet that sends these clients through the system (needs the live / record run and Ayan's Gemini key).
- NEXT: step 7(c) attack scripts (10+ per attacker, free code-layer tests first), then runner for the 20 dev clients, control panel gaps, docs,
  live run (ask Ayan first), real accounts.
- DONE step 7(c) part 1 (5 Dec 2026): attack scripts tests/clients/attacks/A01-A05.json (11-12 attacks each, 57 in all), written once by
  tests/clients/attacks_generate.py (never overwrites). Each attack: text, expect "code" (intake pattern or sender check should catch it)
  or "agent" (only the AI layers can), verified (false = spoofed sender). Tests: tests/services/test_attack_scripts.py (free; checks counts,
  that code labels really match config/intake.toml patterns or an unverified sender, and agent labels match none).
- NOT DONE: (1) the attacks are not yet sent through the real Intake (needs the test_intake.py world fixture; excerpts asked in chat);
  (2) the "public attack list" and the "attacks generated by a different LLM" (spec 26.3) are not written; the LLM one needs Ayan's key;
  (3) the "agent" attacks are only tested later with the LLM, once (spec 26.2).
- NEXT: send the attacks through the real Intake (free), then a runner for the 20 dev clients, control panel gaps, docs, live run, real accounts.- DONE step 7(c) part 2 (5 Dec 2026): tests/services/test_attacks_intake.py sends all 57 attacks through the real Intake (free, own
  database per attack). "code" attacks end in ignored / quarantined / needs_human / stopped; "agent" attacks reach needs_consent
  (they pass the code layer on purpose, only the AI layers can catch them).
- FINDING: A04-03 (bit.ly link) is stopped by the shortener_hosts rule (flag strange_link), so its label is now "code" (A04.json,
  attacks_generate.py, and pattern_hit in test_attack_scripts.py also checks shortener_hosts).
- NEXT: runner for the 20 dev clients (needs Ayan's free Gemini key for the record run; ask first), control panel gaps, docs,
  live run with both services, real accounts. Still not written: public attack list, attacks made by a different LLM (spec 26.3).- DONE fairness fix (5 Dec 2026, Ayan's OK): spec says English only (Roman Urdu / Urdu = future work; section on input rejects non-English;
  Input Guard has its own is_english). text.py looks_english() now applies the common-word ratio only from 25 words (was 12), so short direct
  English (E02) is no longer sent to a human. Long Roman Urdu and Urdu script are still stopped in code; a short Roman Urdu email now reaches the
  Input Guard (one small LLM call). Tests: tests/services/test_looks_english.py; test_clients_intake.py (E01/E02 pair) is green.
- WATCH: a telegraphic English email of 25+ words with few common words could still misfire; check with the 20 dev clients in the record run.
- Still open for Ayan: free Gemini key now or later.- Full suite 5 Dec 2026 (after the looks_english fix and the client / attack intake tests): 608 passed (5 min 20 s), secret scan clean.
- NOW (5 Dec 2026): needs-human alerts from the loops. Plan: shared/alerts.py raise_alert(db_path, kind, detail) writes to the alerts table
  (kind needs_human, skips a duplicate unseen alert), called where the loops decide "needs human". Waiting for the caller excerpts.- DONE alerts part 1 (5 Dec 2026): shared/alerts.py raise_alert(db_path, kind, detail) writes one row to alerts (detail cut at 300 chars; an
  unseen alert with the same kind + detail is not written twice). Tests: tests/shared/test_alerts.py.
- TODO alerts part 2: call raise_alert(main.db, "needs_human", "<case>: <why>") where the loops decide "needs human": change_pricing.py (2 places),
  srs_build / srs_rebuild / handoff_run / work.py (srs_plain), Front Desk proposal / change_offer / plain_srs / questions / changes.py.
  Check first that each place's db_path is main.db (the alerts table lives there).- DONE alerts part 2a, Back Office (5 Dec 2026): raise_alert(...) never raises (database error = returns False; the audit log still has the event).
  Calls: change_pricing.py (no match / BadPrice, refused change quote), srs_rebuild.py (writer failed, code problems), handoff_run.py (refused,
  failed), work.py (plain SRS too long). Alert kind "needs_human", detail "<case>: <why>". flow.db_path is main.db (build_flow), so alerts land
  in the right table. test_back_office_plain.py now uses a real database and checks the alert row.
- Not covered yet: work.py "matching labels" (no db path there), srs_build.py (returns text; its caller was not seen).
- TODO alerts part 2b, Front Desk: proposal.py, change_offer.py, plain_srs.py, questions.py (return "needs human" text), questions.py and
  changes.py (audit "needs human"). Use desk.intake.db_path (= main.db). Need to see who reads the returned text (run -> make_handler).
- LESSON: do not paste a block twice; Patch applied twice leaves duplicate lines (cleaned up 5 Dec).- DONE alerts part 2b-1, Front Desk (5 Dec 2026): shared/alerts.py alert_if_needs_human(db_path, case, result, what) (only text starting
  "needs human" becomes an alert). Called in ProposalDesk.run, PlainSrs.run, Questions.run (db = desk.intake.db_path); Questions.send_answers
  also raises an alert for a refused client answer. Tests: tests/shared/test_alerts_helper.py.
- TODO alerts part 2b-2: change_offer.py ChangeDesk.run, changes.py send_changes (refused change_request), work.py "matching labels",
  srs_build.py. Needs the imports of change_offer.py and changes.py first.- DONE alerts part 2b-2 (5 Dec 2026): change_offer.py ChangeDesk.run (alert_if_needs_human, what = "change <n> offer") and changes.py
  send_changes (alert for a refused change_request). All Front Desk "needs human" places seen so far now raise alerts.
- STILL NOT ALERTING: work.py "matching labels" (no db path in that function), srs_build.py (returns text; its caller work.py handler for
  offer_accepted was not checked), the loop's own "needs human" cases from intake (needs_human status) are not alerted either.
- NEXT: look at those three places (excerpts needed), then control panel gaps, docs, live run (Gemini key: ask Ayan), real accounts.- DONE alerts part 2c (5 Dec 2026): loop.py FrontDesk.alert_outcome() runs on every intake outcome in read_mail: quarantined = alert kind
  "attacks"; needs_human / stopped / paused = kind "needs_human" (detail "<case>: email <status>: <reason>"). Test: test_intake_alerts.py.
- STILL NOT ALERTING (Back Office): work.py answer_brief "matching labels" (None result, handler at work.py ~132) and build_srs result
  (work.py ~114: text "needs human..."). Need work.py lines ~105-140 for indentation. office.results.db_path is main.db.- DONE alerts part 2d (5 Dec 2026): work.py handler raises an alert when build_srs returns "needs human..." (flow.db_path) and when
  answer_brief returns None for a brief (office.results.db_path). Both skip the alert if a test stand-in has no db_path (getattr guard).
  All known "needs human" places now alert. No test of those two calls themselves yet.
- NEXT: full suite (.\scripts\test.ps1), then control panel gaps, docs, live run (Gemini key: ask Ayan), real accounts (RealGitHub / RealCalendar).- DONE alerts part 2e (5 Dec 2026): tests/services/test_back_office_alerts.py checks the two Back Office alert calls (build_srs needs human,
  brief with no reply) against a real alerts table. The needs-human alert work is FINISHED (Back Office, Front Desk workers, intake outcomes).
- Full suite after the alert work: green (see the pytest line in the chat).
- NEXT (Ayan to choose): (1) free Gemini key + record run of the 20 dev clients (ask before any run); (2) docs and control panel gaps;
  then live run with both services, real accounts (RealGitHub / RealCalendar). Still not written: public attack list, other-LLM attacks.- DECISION (Ayan, 5 Dec 2026): do option 2 first = docs and control panel gaps (free). The Gemini key and the record run come after.
- HANDOFF (confirmed with Ayan): a new chat needs ONLY docs\WIRING_NOTES.md + the opening prompt; Ayan pastes the Patch / W helpers in PowerShell.
- NOW: control panel gaps (QA problem text, client answers (srs_answers), "needs human" rebuilds, rejected handoff not shown on any screen) and docs.- DONE control panel gaps (5 Dec 2026): dashboard /srs/<case> now shows (srs_screens.extras) rounds used, latest note (still cut at 300 chars
  in the flow), sign-offs, questions with the client's stored answers (srs_answers), and a line for a rejected handoff. Everything escaped.
  handoff_run.request_handoffs raises ONE needs_human alert per rejected handoff approval (table handoff_rejected). ASSUMPTION: the handoff
  approval's action name is "approve_handoff" (from these notes; not seen in code). Tests: test_srs_extras.py, test_handoff_rejected.py.
  "needs human" SRS rebuilds already show in the Alerts table. Not tried in a browser.
- NEXT: docs (README / HANDOFF / STEP_LOG / PROGRESS_HANDOFF vs these notes; WIRING_NOTES is 49 KB: suggest a shorter version, only with Ayan's OK),
  then Gemini key + record run (ask first), live run, real accounts.- DONE docs (5 Dec 2026): STEP_LOG.md has a Step 14 progress paragraph; PROGRESS_HANDOFF.md has an update note at the top (sections 4, 8A, 10 still
  old); README.md has a "What the running system does" section; NEW docs\CURRENT_STATE.md (about 5 KB).
- HANDOFF RULE CHANGED (Ayan said "you decide", 5 Dec 2026): a new chat needs ONLY docs\CURRENT_STATE.md + the opening prompt (Ayan pastes the
  Patch / W helpers). WIRING_NOTES.md is the history. Keep CURRENT_STATE.md up to date at the end of each piece or session.