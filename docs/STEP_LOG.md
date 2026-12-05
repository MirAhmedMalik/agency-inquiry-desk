# Step log

## Step 0: Setup

**Plan:** folders, Git, virtual environment with pinned libraries, secret scan with hooks, pytest, setup/run/test scripts, README, license, CI, private GitHub repo, protect `main`.
**Tests:** settings load with no keys; a planted key is caught; fresh clone runs setup and tests.

**Done and tested locally:** setup, 6 free tests, secret scan, run script, fresh clone (setup and tests pass).

**GitHub:** private repo created and pushed; first CI run passed (34 seconds, includes secret scan).

**Step 0 finished.** `main` protection is replaced by the merge-after-CI rule; free CI minutes checked (see REPORT_NOTES).

(Earlier note: protecting `main` is refused (HTTP 403: needs GitHub Pro or a public repo). Waiting for Mir to choose a replacement. Both are now settled.)

## Step 1: Foundation

**Plan (branch `step-1-foundation`):**
- `shared/clock.py` (real and fake clock), `shared/config.py` + `config/*.toml` (caps, models, agency profile).
- `shared/database.py` (main database), `shared/audit.py` (separate database, append-only, keyed chain, end-of-chain checkpoint, personal details hidden).
- `shared/llm/` (one door: cost cap checked before each call, fixed reply form with one retry, cache, fallback, replay).
- `scripts/init_db.py`, `scripts/check_audit.py`; setup runs the first.
- Tests: chain break detected; cap blocks a call; replay works with no provider.

**Built:** everything in the plan. Setup now creates the databases.
**Tested:** 31 free tests pass: chain change, removal and cut-off detected; each cap blocks before the call; replay works and never calls a provider.
**Fixed:** a setup script typo; one wrong number in a test; audit checkpoint made safe for two writers.
**Left for later:** see "Step 1 limits" in REPORT_NOTES.

**Where I stopped:** pull request 1 (`step-1-foundation`) is open. Next: check that CI is green, merge it into `main` (merge-after-CI rule), then start step 2 (read spec 6, 14, 19) on a new branch.
Merged into `main` after CI passed.

## Step 2: Two services

**Plan (branch `step-2-two-services`):** Front Desk and Back Office as separate processes; official A2A library; the eight fixed message types with field rules; Ed25519 signing; expiry; repeated IDs ignored; fake Back Office agent.
**Built:** as planned (`shared/a2a/`, `services/`). The run command now starts both and shows accepted, duplicate, rejected.
**Tested:** 50 free tests pass; a real run of both services works and the audit log stays intact.
**Left for later:** see "Step 2 limits" in REPORT_NOTES.

**Where I stopped:** pull request for step 2 opened. Next: merge after green CI, then step 3 (read spec 3, 11, 20, 23).
Merged into `main` after CI passed.

## Step 3: Access

**Plan (branch `step-3-access`):** staff logins with phone-app code, six roles from `config/permissions.toml`, four-eyes, one-use approval tokens, per-case agent keys, emergency stop and case pause wired into services and the LLM layer.
**Built:** as planned (`shared/auth/`, `shared/control.py`).
**Tested:** 71 free tests pass, including every role against every action, token misuse, and the stop.
**Fixed:** one file write failed once while editing (Windows); re-run was fine.
**Left for later:** see "Step 3 limits" in REPORT_NOTES.

Merged into `main` after CI passed.

## Step 4: Email in

**Plan (branch `step-4-email-in`):** folder mailbox, code checks, attachments, case matching, consent hold, approved-only sender, Input Guard.
**Built:** `services/front_desk/intake/`, `outbound.py`, `agents/input_guard.py`, settings and prompt files.
**Tested:** 117 free tests pass: hidden text, bad files, and loops are caught.
**Fixed:** quarantined originals are now kept (encrypted) for human review.
**Left for later:** see "Step 4 limits". The one-time LLM test of the Input Guard needs a free LLM key.

Merged into `main` after CI passed.

## Step 5: Data

**Plan (branch `step-5-data`):** catalog, price list, past projects, search, sheet builder, plain-word checks, seed and reset scripts. (Test clients are written at step 6.)
**Built:** as planned. Setup now builds the 8 sheets.
**Tested:** 146 free tests pass: search returns the right solution and ID; every sheet passes the plain-word checks.
**Fixed:** one dropped download; a secret-scan false alarm on fingerprints.
**Left for later:** embedding search; a person reading the sheets.

Merged into `main` after CI passed.

## Step 6: Discovery

**Where I stopped:** not started. Branch `step-6-discovery` is ready. The Gemini key is in `.env` and was accepted (model list only). Next: read spec 5.5, 7, 13; add the Gemini provider to `shared/llm/` (pick a current model ID from the model list; free limits are not published, so handle rate limits); build the Discovery agent, case file, and first test clients with free tests; then ask Mir before the first real AI test (spec 26.2), including the pending 3 to 5 Input Guard examples.

**Plan:** Gemini provider; case file; Discovery rules in code plus agent; coordinator; first 5 test clients; free tests; then the one-time real AI check (ask first).
**Built:** as planned (see REPORT_NOTES for what is not wired in).
**Tested:** free tests pass with a stand-in AI. **Real AI check not run**, so "finds hidden needs within the round limit" is **not yet shown**.

**Where I stopped:** waiting for Mir's OK to run `scripts/run_discovery_check.py --yes` (5 fake clients, at most 50 free calls plus retries). Then: check results, fix, open pull request.

**Real AI check done (Mir approved, free tier).** Latest per client: 14/15 needs, 2 to 3 rounds, after three fixes (see REPORT_NOTES). Results: `docs/results/discovery_first_check.json`.

**Where I stopped:** step 6 pull request opened. Next: merge after green CI, then step 7 (read spec 5.2, 5.3, 6.2, 8).
Merged into `main` after CI passed.

## Step 7: Matching and demo

**Plan (branch `step-7-matching`):** numbered catalog entries; translator, matching with code rules, Risk check 1, Demo Guide; a small matching set with answer keys written first; free tests; then the one-time AI check (ask first).
**Built:** as planned. **Tested:** 217 free tests pass with a stand-in AI.

**Where I stopped:** waiting for Mir's OK to run `scripts/run_matching_check.py --yes` (13 planned free calls). "No wrong Covered in the small set" is not yet shown.

**Real AI check done (Mir approved, free tier):** matching 18/19, 0 wrong Covered; risk 3/3; demo 3/3. Results in `docs/results/matching_first_check.json`.

**Where I stopped:** step 7 pull request opened. Next: merge after green CI, then step 8 (read spec 10, 13, 19). Before the Estimator: ask Mir about downloading a small embedding model (check name, size, license first). Also still open: wiring the steps together (see "not wired" notes of steps 6 and 7).
Merged into `main` after CI passed.

## Step 8: Money and proposal

**Plan (branch `step-8-money`):** one price engine with verification; Estimator; price checks; Risk check 2; Proposal Writer and PDF; Output Reviewer on a different model; Negotiator.
**Built:** as planned (see "Step 8 limits"). **Tested:** 261 free tests: prices match the price list; bad prices are blocked.

**Where I stopped:** waiting for Mir's OK to run `scripts/run_money_check.py --yes` (11 planned free calls).

**Real AI check (Mir approved):** writer 2/2, negotiator 4/4, reviewer only 2/5 ran (both correct); 3 blocked by HTTP 429.
**Done-when for step 8** (prices match the price list; bad prices blocked) is shown by free tests.

**Where I stopped:** step 8 pull request opened. Next: merge after green CI. Later, when the limit has reset: `scripts/run_money_check.py --yes "review honest" "review invented feature" "review talks to the checker"` (ask Mir first). Then step 9 (read spec 3.3, 11, 16). Open: model backup for the reviewer; embedding model question; wiring the steps together.
Merged into `main` after CI passed.

## Step 9: Approvals

**Plan (branch `step-9-approvals`):** approval queue with reasons and differences, timeouts, review timing; approved sending of drafts and offers (price and message approval); client one-time code; consent and summary-confirm flow.
**Built:** as planned. **Tested:** 278 free tests: a changed document voids approval; codes work once. No AI calls in this step.
**Fixed:** spoofed email could freeze a real case.
**Weekly limit:** Mir allowed up to 80% on 30 Nov.

**Where I stopped:** step 9 pull request opened. Open for Mir: what the emergency override may skip. Next: merge after green CI, then step 10 (read spec 5.5, 6.2, 9).
Merged into `main` after CI passed.

## Step 10: SRS path

**Plan (branch `step-10-srs`):** emergency override (narrow); SRS data and two versions from one source; SRS Writer, QA Reviewer (code checks plus AI), Ops Review agent; the path state machine with loop limits and sign-offs.
**Built:** as planned. **Tested:** free tests for planted errors and every loop limit.

**Where I stopped:** waiting for Mir's OK to run `scripts/run_srs_check.py --yes` (6 planned free calls). Then step 11 (read spec 12, 14.2, 19, 20): GitHub and Calendar tool servers, real test accounts, real Gmail. Step 11 needs Mir (accounts, logins).

**Real AI check done (Mir approved):** QA caught 3/3 planted errors with 2 false alarms on the clean document; writer and ops questions usable; see REPORT_NOTES.
**Where I stopped:** step 10 pull request open. Next: merge after green CI, then step 11 (read spec 12, 14.2, 19, 20). Step 11 needs Mir: new GitHub test account decision (check GitHub's one-free-account rule), Google Calendar and Gmail OAuth, real logins. Also open: the second AI provider for the reviewer; embedding model question; wiring the steps together.
Merged into `main` after CI passed.

## Step 11: Handoff (part 1 of 2)

**Plan (branch `step-11-handoff`):** our own tool server for GitHub and Calendar; the Handoff agent's code (plan, approval, run); fakes for tests; real REST clients written but untested live; then the real accounts and real Gmail with Mir.
**Built:** the first part. **Tested:** 15 free tests: no duplicates, everything private, crash resume, no deleting, locked package.

**Decision (2 Dec 2026, Mir: "choose whatever is best and safest"):** the real accounts and real Gmail are done LAST, after steps 12 to 14 are built on fakes, so test logins do not expire in between and no work is redone. Then Mir is guided through them in one sitting.

**Where I stopped:** part 1 done and a pull request opened. **Part 2 needs Mir:** (1) a free GitHub **machine account** (one allowed; Mir sets it up and accepts the terms) with a fine-grained token limited to one test repo place; (2) Google Calendar and Gmail for the project Gmail (OAuth; Mir logs in); (3) real Gmail reading and sending (not built). Then a real end-to-end run with fake client data, and fill `allowed_owner` and `calendar_id` in `config/handoff.toml`.

## Step 12: After the deal

**Plan (branch `step-12-after-deal`):** follow-up reminders and On hold; Scope Watcher with human decisions; change requests gated by client approval; learning step; overrun alerts.
**Built:** as planned (see "Step 12 limits"). **Tested:** free tests on the fake clock: reminders work; alerts fire at the set levels.

**Where I stopped:** step 12 done locally; pull request next. Then step 13 (control panel: read spec 16.3, 22, 23). Real accounts stay last (see Step 11 decision).

## Step 13: Control panel

**Plan (branch `step-13-control-panel`):** modes, pauses, takeover/restart, feedback, Watchdog, overview numbers, reports, client rights; a local web dashboard on top; tests.
**Built:** as planned (see "Step 13 limits" in REPORT_NOTES for what is left out). **Tested:** free tests: a paused agent cannot act; the emergency stop halts all agents; the Watchdog trips on a fake cost spike; safe and maintenance modes hold mail; the dashboard refuses other computers and unchecked changes; deletion needs a second Owner and keeps the audit chain intact.

**Where I stopped:** step 13 built locally; pull request next (after step 12 merges). Then step 14 (final testing: read spec 25, 26, 29, 30), which needs Mir (cost, accounts). Real accounts and real Gmail are still last (see Step 11 decision).

Merged into `main` after CI passed (PR 12 and PR 13, 2 Dec 2026, on Mir's yes).

## Step 14: Final testing (started)

**Plan (branch `step-14-final-testing`):** (1) fresh-clone proof; (2) wire the steps into one flow in replay mode (email in, discovery, matching, proposal, approval, SRS path, handoff on fakes), free; (3) write the 30 test clients and answer keys, free; (4) attack and break-it tests, free layers; (5) baseline and final LLM runs (cost, ask Mir first); (6) runbook, risk register, results tables.
**Done:** (1) On a fresh clone in `var/fresh`: setup, run, and test commands all worked with no keys; 370 free tests passed (3 min 44 s). README steps worked as written.

**Where I stopped:** wiring (2) is next. It is the biggest open gap: the running services still use the fake agent, and notes in REPORT_NOTES say the stages are called by code but not chained. No LLM money has been spent in step 14.

**Step 14 progress (5 Dec 2026):** wiring done in code: both services run loops (mail, approvals, offers, SRS path, QA / Ops runner, handoff, change path,
client questions, case states, demo reopen and re-brief, reminders, Watchdog), the fake agent is gone from the Back Office handler, a scripted approver exists for test mode only.
30 hidden test clients and 57 attack scripts are written, with free tests (all pass). Needs-human alerts reach the dashboard. A fairness bug was found and fixed
(short direct English was sent to a human). 615 free tests pass. No LLM money has been spent in step 14.
**Where I stopped:** docs updated. Next: free Gemini key and record run of the 20 dev clients (ask Mir / Ayan first), then the first live run with both services.
Details: docs/CURRENT_STATE.md and docs/WIRING_NOTES.md.