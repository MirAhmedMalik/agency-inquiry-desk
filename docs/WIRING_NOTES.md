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