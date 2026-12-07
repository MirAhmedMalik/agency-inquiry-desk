# Report notes: anything cut, limited, or changed

- No Docker on this laptop. Isolation will use separate limited accounts and processes.
- No university PC. The fresh-install test is a fresh clone on the same laptop (weaker proof).
- License: "All rights reserved" while private (Claude Code's choice at step 0; the team can change it).
- Secret scan (detect-secrets) checks the current files at each commit and push, not older history. It can miss unusual secret formats. The local hooks can be skipped by hand; CI scans again.
- Branch protection for `main` is not available for a private repo on this GitHub plan (GitHub answered HTTP 403, 27 Nov 2026). Replacement: work on a branch and merge into `main` only after CI passes. **GitHub does not enforce this.** Mir left the choice to Claude Code (27 Nov 2026). Ayan should review.
- GitHub Actions (checked 27 Nov 2026, GitHub billing docs): GitHub Free includes 12 USD of compute per month for private repos; Windows costs 0.010 USD per minute (about 1,200 minutes). With no payment method, runs stop when it is used up. The first run took 34 seconds.

## Step 1 limits
- LLM layer: no real provider is connected yet; tested with fake providers only. Real free providers (and their limits and terms) are added and checked when the first agent needs them. There are no real recordings yet.
- Cost estimate counts input bytes as tokens (on the high side) plus the maximum output. A failed call keeps its estimate booked.
- Cap values chosen by Claude Code (spec gives only the total): 0.10 USD per case, 0.50 USD per day, 3.00 USD total, warning at 80%. They are settings.
- A cap warning is written to the audit log only; staff alerts come with the control panel (step 13).
- Audit log: the daily automatic integrity check, alerts, backups, timeline view and export are not built yet (check is manual: `scripts/check_audit.py`).
- Audit log: the "agents can write but cannot read" rule is not yet enforced by the computer; that needs the separate services and accounts (steps 2 and 3).
- Audit log: the key sits next to the database (outside it, same folder and user). Someone who controls the machine can rewrite the log; restoring an older checkpoint together with cutting records would also go unnoticed.
- Hiding personal details in the log is a pattern-based backstop. It does not catch names or addresses; code must pass case numbers only.
- Encryption of sensitive fields and one-place storage of client contact details come with case data.

## Step 2 limits
- The two services are separate processes but run under the **same Windows user**. Each loads only its own signing key, but the computer does not stop it reading the other's key file or the shared audit key. Separate limited accounts (spec 17) are **not set up yet** (needs a system change and Mir's permission).
- Messages are signed but **not encrypted**: plain HTTP on 127.0.0.1 only (spec 17 asks for encrypted connections).
- All agents are fake stand-ins. The fields of matching results, questions, and approvals are provisional; the approval token is a placeholder until step 3.
- A stop message is accepted and recorded but stops nothing yet (emergency stop is step 3).
- If handling a message fails, it stays 'new' in the queue; automatic retry is not built yet.
- No rate limit between services yet. Signing key rotation is not built.
- Library licenses (installed package data, 27 Nov 2026): permissive (MIT, BSD, Apache-2.0, PSF) except certifi (MPL-2.0). detect-secrets lists none in its metadata; its license file is Apache-2.0. A scan for known security holes is not set up yet.
- A2A: official `a2a-sdk` 1.3.1, protocol version 1.0, JSON-RPC.

## Step 3 limits
- No screens or commands for logins, approvals, or the emergency stop yet; they are code with tests. Screens come with the dashboard.
- Four-eyes needs two different people. For staff and settings changes only Owners are allowed, so the system needs **two Owner accounts** (set up by hand once). With one real person, four-eyes is not real: note this for the viva.
- Emergency override of approvals (spec 11) is **not built**: the spec does not say what it may skip. To be decided at step 9.
- Approval reminders and escalation, and showing reasons and differences to approvers, come at step 9.
- Settings changes through four-eyes have permissions, but there is no settings editor yet.
- Rate limits: only the login lockout exists. Limits per client, staff member, and agent are **not built** (client limits at step 4).
- The "pause one agent / one team", safe mode, and maintenance mode controls come at step 13.
- Agent permissions are enforced where code asks. Tool servers (step 11) must call this check. All processes share one database and Windows user, so a hostile program on this computer could bypass it.
- The emergency stop acts at the next permission check, LLM call, token use, or message. A call already in progress finishes; its result still cannot be sent without a usable token.
- An account lockout can be triggered by anyone who knows a user name.
- The permission table is the spec's first version plus actions it implies (sign-offs, config approval, data deletion approval, resume).

## Step 4 limits
- The "fake mail server" is a **local folder of email files**, not a network mail server. Real Gmail comes at step 11.
- The Front Desk service does not yet watch the mailbox by itself; intake runs when called. This gets wired in with the agents.
- Sender check trusts an `Authentication-Results` header from our mail server's name; in fake mail we write it ourselves. Must be re-checked against real Gmail at step 11. No header means quarantine.
- Hidden-text detection covers inline styles, hidden elements, comments, and invisible characters. Text hidden by CSS class rules, same-colour backgrounds, or images is **not** detected.
- Attack patterns are a short English list and can be avoided by rewording. Long coded text is only partly detected.
- PDF checks look for active content markers and may miss compressed or disguised ones. PDF text is not checked for hidden (white or tiny) text. Images are not read (no OCR). **No virus scan.**
- The "strange link" and English checks are rough rules and can be wrong both ways.
- Hiding card, ID, and password numbers is pattern based; other formats can slip through.
- The neutral reply for quarantined emails, the short reply for empty or off-topic emails, grouping many emails into one, extra contacts named by the client, and slowing or auto-blocking repeat attackers are **not built yet**.
- Conversation-wide watch for slow attacks and canary words are not built yet (canary check belongs with the Output Reviewer, step 8).
- A "stop" reply stops the case and flags it; deleting the data is a staff action that is not built yet (step 13).
- The consent notice waits for human approval: spec 13 lets fixed messages go automatically, but spec 19 requires approval for the first email to a new address. The stricter rule is followed.
- The Input Guard has **not been tested with a real AI** yet (no provider or key). Its code checks are tested with a stand-in.
- pypdf 7.2.0 added (BSD-3-Clause).

## Step 5 limits
- The catalog (8 solutions), all prices, and the 15 past projects are **invented**.
- Search matches **words, not meaning** (BM25 plus extra search words per solution). It will miss requests worded very differently. The spec's light embedding model (RAG, spec 10.1 and 27) is **not added yet**: it means downloading a model, which needs a size and license check and Mir's OK. To be done by step 8.
- Search was tested with 8 requests written by the builder, plus 3 unrelated ones. This is not a measure of accuracy.
- Sheet wording was drafted by AI. It is locked so it cannot change unnoticed, but **no person has read or edited it yet**. Mir (or Ayan) must read the 8 sheets, then run `scripts/seed.py --lock` after any edit. Classmate reading comes at step 14.
- Mock screens are very simple boxes with titles, and are also not yet approved by a person.
- The lock file is skipped by the secret scan (it holds only fingerprints; a test checks that).
- "Cannot be changed by agents" means the code offers no way to write the data files; the operating system does not enforce it.
- The reading score is an estimate (syllables are guessed).
- The reset script was not run in tests, because it deletes data.
- reportlab 5.1.2 (BSD) and pillow 13.0.0 (MIT-CMU) added.

## Free LLM providers (checked 27 Nov 2026 by reading the official pages with a helper agent)
- Gemini free tier: content is used to improve Google products and may be read by human reviewers; users must be 18 or older; only "available regions" (Pakistan's availability **not checked**). So: fake data only. Free request limits for most models are **not published** on the pages read. Source: ai.google.dev (redirects to aistudio.google.com/docs: pricing, rate-limits, terms).
- Groq: the limits table did not clearly say whether it is the free plan. Not confirmed. Source: console.groq.com/docs/rate-limits.
- Model names must be checked again when the key is first used.

## Step 6 limits
- The Gemini model names in `config/settings.toml` appeared in the account's model list (27 Nov 2026); not yet tried with a real AI call. Both fallbacks are from the same provider, so a Google outage stops everything. No second provider or paid backup yet.
- The free provider is priced at 0, so the money caps do not limit it. This assumes **no billing** is set up on the key. There is no limit on the number of free calls.
- Plain-word checks on AI questions use the banned-word list, sentence length, links, and a few promise phrases. No reading-score check on questions. A technical or misleading phrase can slip through; a human approves every draft.
- "Contradiction" is detected when a known answer changes; a new answer worded differently is also asked again, and an answer that contradicts a different item is only caught if the AI notices.
- After a re-asked question, the new answer becomes current (all versions are kept).
- The email sender code sends only fixed templates and approved text; the path from an approved discovery draft to the outbox, and reading the client's "yes, that is right" confirmation, are **not wired in yet**. The services do not run the coordinator by themselves yet.
- Test clients: 5 of the 30 are written (development set). Scoring "needs found" is a rough word match.
- The case file does not yet hold SRS versions or approvals; "On hold" after 14 idle days comes at step 12.

## Step 6: first real AI check (27 Nov 2026, free Gemini, fake clients)
**Latest result per client:** needs found 14 of 15 by the answer key (TC-01, 02, 03, 05: 3/3; TC-04: 2/3), in 2 to 3 question rounds (limit 4), no questions flagged by the code checks. Not a one-shot result:
1. First try on TC-01: 2/3. "Users" and "must-haves" were never asked, so the kitchen screen was missed; it also wrote Indian rupees. Fix: always ask both once; PKR (Discovery prompt v2).
2. Stronger models often failed (HTTP 503, 429, timeouts). A full run gave two "wrong form twice" failures and was stopped. Likely cause (not proven): hidden "thinking" used up the output limit. Fix: report unfinished answers as provider errors, limit raised to 8000, lighter model added as last backup. It was not shown which model produced each failed or successful answer; the lighter model probably answered much of it.
3. TC-05 (rude, impatient) was wrongly quarantined by the Input Guard. Fix: Input Guard prompt v2.
- These fixes were tuned on the same 5 development clients, so the score is optimistic. The 10 sealed clients are the fair test. After the fixes only the failed clients were rerun, so TC-02, 03, 04 passed the Input Guard with prompt v1.
- TC-04's missing point was in fact captured as "remaining inventory"; the answer key (words "stock" or "left") was not changed.
- **Open problem:** that shows the AI can put a technical word ("inventory") into a fact, which the "what we understood" email shows to the client. Facts are not checked for technical words; only the approving human would catch it.
- The simulated client answers each question with its prepared answer, which is easier than a real person. Scoring is a word match.
- Not tested with the real AI: attacks against the Input Guard or Discovery (due with the attacker clients).
- "An angry or rude client gets one calm reply, then a human takes over" (spec 13) is not built.
- Saved answers in `data/recordings/` match only the exact same inputs and prompt versions; they are not yet a working replay demo.

## Step 7 limits
- Matching, translator, Risk check 1, and Demo Guide are tested with a stand-in AI only so far.
- **Not wired together yet:** the confirmed case file is not yet sent to the Back Office as an A2A message and its result is not sent back (the running Back Office still uses the fake agent); the demo draft does not enter the approval queue or get sent; the client's reaction to the demo does not yet reopen Discovery (the one extra round exists in code); case states (spec 5.4) are not all tracked.
- A risk flag is saved and logged; there is no screen or alert for the human yet, and nothing pauses the case on a flag.
- The "not looking related" backstop for Covered only checks for one shared word. It can pass a wrong proof, and can send a right one to a human.
- Code cannot tell whether a proof covers **all** of a need. That relies on the AI and the human approver.
- Ties between solutions are only detected when they have the same number of matched needs.
- The Demo Guide note is checked for hard words, prices, dates, and links; code cannot check that every claim in it is in the catalog (Output Reviewer, step 8, and a human).
- Back Office results are stored **unencrypted** in `back_office.db` (client needs, no contact details). The Back Office shares `main.db` for permissions, so the computer does not stop it reading Front Desk tables (contact details are encrypted, but the key file is readable by the same user).
- Risk rules are a short English word list; they will miss cases and can flag harmless ones.
- The matching test set is small (5 cases, 19 needs) and written by the builder.

## Step 7: first real AI check (27 Nov 2026, free Gemini, fake data, one run, no prompt changes)
- Matching: **18 of 19** needs got an accepted label; **0 wrong "Covered"**.
- The miss: "try clothes on virtually with the phone camera" was labelled `not_possible` (accepted: gap or needs_human). This would wrongly turn work away, so **a human must check every "not possible"** before the client is told. The screen that shows this is not built yet.
- Risk check 1: the scam and the betting requests were flagged by both the rules and the AI; the normal request got no flag (3 examples only).
- Demo Guide: chose the expected solution for 2 clients and nothing for the farm (3 of 3).
- Translator: 2 outputs read by Claude Code only; not scored.
- **All 13 successful answers came from the small backup model `gemini-3.5-flash-lite`**; the stronger free models failed in this run. These results say nothing about the stronger models, and the spec's "stronger model for hard jobs" is not being met in practice on the free tier.
- The set is small, written by the builder, and mostly clear-cut. It is not a measure of accuracy on real requests.

## Step 8 limits
- **Estimator uses no AI** (retrieval and arithmetic only). Past-project search matches **words, not meaning**; the spec's embedding model (RAG) is **still not added** (needs a model download and Mir's OK).
- Leave-one-out on the 15 invented past projects: average error about **57%**. This only shows the method runs; the data is invented. Some projects have no similar one once removed.
- The hour method (shortest x 0.85, average, longest x 1.25; wider for low confidence) and all check thresholds are choices by Claude Code, kept in `config/estimate.toml`.
- Oversight and risk buffer are separate lines in the internal quote. The **client's proposal shows only the option totals**, not these lines or the hourly rate (to keep internal information out). Please confirm.
- The proposal gives no delivery date, only "dates will be agreed": the spec asks for price **and time** per option. Time per option is **not built** (no rule for turning hours into dates).
- Settings changes are priced by simple word rules (logo or colors, language, otherwise menu or items).
- Discounts: always sent to a human; there is no way yet for the Owner to apply one.
- Price "blocked" and "review" results are returned by code; there is no screen yet, and they are not tied into one pipeline that stops a proposal. The Owner's price approval exists as a permission; requiring both it and the message approval before sending is **not wired**.
- The proposal PDF cannot yet be attached and sent by the sender code.
- The canary marker is written in the prompt files in the repo, so it only catches accidental leaks by the AI.
- Risk check 2 covers budget and low confidence. It does not judge whether the deadline fits the hours.
- Change requests, phase plans beyond "start with Basic", and price alerts (10.6) come later.

## Step 8: first real AI check (27 Nov 2026, free Gemini, fake data; INCOMPLETE)
- Proposal Writer: 2 of 2 drafts passed the code checks. (Wording read by Claude Code only; e.g. "a system to give reward points" is stiff, and "notes to remind people" is vague.)
- Negotiator: **4 of 4** chose the expected move (cheaper, discount to a human, angry to a human, agrees).
- Output Reviewer: only **2 of 5** checks ran: "made bigger" and "rude" were both correctly failed by the AI. **Not tested:** "honest draft passes", "invented feature", "text talking to the checker". For those, both reviewer models failed and the draft was blocked (fail safe). That shows the fail-safe works, not that the checker catches them.
- The last errors were HTTP 429 (too many requests) from both `gemini-3.6-flash` and `gemini-3.8-flash`; probably the free limit, whose size and reset time are not published on the pages we read.
- **Consequence:** because the checker must use a different model from the writer, the system can block every proposal whenever those two models are unavailable. A second free provider or a verified extra model is needed before the demo.

## Step 9 limits
- No screens: approvers use code only. The approval screen comes with the control panel (step 13).
- **Emergency override (spec 11) is NOT built.** The spec does not say what it may skip. Waiting for Mir's decision.
- Reminders and escalation create log notices only (no email or screen alert) and run only when `check_timeouts` is called; nothing calls it on a timer yet. "Working hours" ignores public holidays.
- Reviewing speed is measured from first opening to decision; it does not show the approver really read it. Spot checks are only listed; recording their outcome is not built.
- Sending an offer uses up the price token first; if the second approval then fails, the price must be approved again (safe, but extra work).
- The client code is sent in a second, fixed-template email after the approved offer. The fake outbox holds it unencrypted.
- A client code proves control of the case's mailbox only, not who the person is. 15 minutes is short for email replies; at most 3 codes per offer, then a human.
- A failure while writing the file after the token is used loses that send (no automatic retry); the offer must be approved again.
- Still not wired by one coordinator: reading the client's code or "yes, that is right" from new emails is done by calling the functions; matching and pricing do not feed the offer queue by themselves; the running services do not watch the mailbox.
- Spec 5.2 assumption (SRS summary and price approved together in one approval): the code approves one document version, so it supports this; **to be confirmed by Mir** before step 10 is finished.
- Fixed a bug found by the new tests: a spoofed email (failed sender check) on a case thread could put the real case into quarantine. Now only that email is quarantined.

## Step 10 limits
- The SRS template (10 sections) is invented (spec 9). Sections 1, 2, 5, 6, 8, 9, 10 and both printed versions are built by code from the quote and the matching result; only the "why", "test", "plain" sentences, assumptions, and questions come from the AI.
- **Emergency override built (Mir: "do anything suitable according to proposal"):** an Owner may skip ONLY the four-eyes rule for an item they worked on, needs the "emergency override" permission, a reason, and a fresh password; each use is logged and must be reviewed by a different Owner. It never skips the content check, the role check, the client's code, or the emergency stop. Claude Code chose this narrow reading because the spec does not say what is skipped. Ayan should review it.
- "Only the changed parts are approved again" (spec 5.5): a new version needs a new approval of the whole version (the step 9 rule that a changed document voids approval). Reviewers are shown which requirements changed, and the AI QA read is told to look at those first. Whether to approve only changed parts is **not** done.
- Owner decision at a loop limit resets the counters ("one more try") or closes the case. The limits (3 each, including QA and Ops rounds) are settings; the spec gives the limit only for client and Approver rounds.
- The client's confirmation of the SRS uses the step 9 code on the proposal. The plain SRS version is **not yet attached** to that approved message (the offer bundle would carry both); so far only the two renderings exist.
- Open client questions from Ops are stored; they are **not yet sent** to the Front Desk as client questions or answered through the flow.
- The CSE review has no screen: it is a function. The flow is not triggered by the running services.
- Code cannot judge whether a test truly proves a requirement; vague wording is caught by a word list. Contradictions and missing dependencies rely on the AI reader.
- Priorities (must/nice) come from the matching step, not from the writer.
- Section 10 (approvals list) is filled by the flow's sign-off table but not printed into the document yet.

## Step 10: first real AI check (2 Dec 2026, free Gemini, fake data, one run, no prompt changes)
- QA Reviewer on planted errors that the code checks cannot see: **3 of 3 caught** (a contradiction, a hidden dependency on a card payment, a test that cannot fail). **But it also raised 2 problems on the clean SRS** (false alarms: one real-looking mismatch between my test goal "orders by phone" and "home delivery", and a weak "conflict" about a reward rate). So QA will sometimes send good work back, which costs a round. The set is 4 documents written by the builder.
- In every review the AI also repeated the same "phone vs delivery" point, which comes from my test goal wording, not from a real client.
- SRS Writer: accepted by the code checks (2 gaps). One open question says "per **dollar** spent": the currency of AI-written questions and assumptions is **not checked** (PKR is the rule). A human must read section 7.
- Ops Review: 3 questions, all marked as for the client; reasonable but tied to the test's phone wording. Not scored.
- All 6 successful answers came from `gemini-3.5-flash-lite`; the stronger models timed out. The "different model for the checker" rule is not met on the free tier for QA (the QA call used the strong list, which fell back to the small model).

## Step 11 (part 1, fake accounts) limits
- **Not done yet: the real test accounts and real Gmail.** They need Mir (accounts, logins, permissions). Everything below was tested with fakes and with recorded-style mock replies only; the real GitHub and Calendar clients (`mcp_servers/backends.py`) have **never talked to the real services**.
- GitHub rules (checked 2 Dec 2026, GitHub terms and docs): one person may keep **one free personal account**, plus **one free machine account** (set up by a human who accepts the terms, used only for automated tasks). So the spec's "new GitHub account for testing" must be a **machine account**, not a second personal account. Whether a free organization can own private repos was **not stated** on the page read.
- Tool server (`mcp_servers/handoff_server.py`) checks on every call: the agent's own key, the case, the agent's permission, the emergency stop, and an approved running handoff. The repo name, owner, privacy, file paths, issue and event names are fixed by the server. There is no tool or backend function to delete, list, overwrite, or make anything public.
- One approval token starts a handoff run; later actions are tied to that run (a token works once, so it cannot cover many calls). A restart continues the same run. Finished steps are skipped; a step that may have succeeded before a crash is looked up first (by a marker in the issue, the event, the repo name, or the file path) and not created again.
- If a step fails, nothing is rolled back and the case stays "ready" with a log entry for a human ("NEEDS HUMAN"). There is no screen or email alert for this yet.
- After a finished handoff the SRS is locked (state `handed_off`); later changes would be change requests (step 12, not built).
- The handoff package has: README, the SRS, and a package file (sign-offs, solution, settings changes, agreed estimate, answered Ops questions, risks). **QA's problem lists are not saved anywhere**, so a "QA report" is not in the package; only the QA sign-off is. Client contact details are deliberately kept out of GitHub.
- The welcome message is a **fixed template**, not AI-written, and so not run through the Output Reviewer; a human still approves it before sending (spec 12 asks for an AI-written message).
- Calendar dates (kickoff 3 working days after approval; three equal milestones from the estimated hours at 6 hours per day) are Claude Code's choice, are for internal planning, and ignore holidays. They are not shown to or promised to the client.
- mcp 2.3.0 (MIT) added. Tool-server errors reach the caller only as "Error executing tool"; the real reason is in the audit log.

## Step 12 limits
- **Follow-up:** only the two fixed-template reminders go without a human (day 3 and day 7 after our last message), and only to a client whose first message a human had approved. After day 14 the case is "on hold" and a log entry says a human must be told; **no screen or email alert** reaches the human yet. Nothing runs the reminder check on a timer; it must be called. "Working hours" ignore holidays. "No reply" means no new email counted as ready; an auto-reply or bounce does not restart the clock.
- **Scope Watcher:** the AI only suggests; a human (Owner or Approver) chooses included, goodwill, change order, or declined. Goodwill and declined need a recorded reason. A change order creates a change request record, but the **link from the decision to the change request is not automatic**, and a decline message to the client is not drafted.
- **Change requests:** priced by the price engine from estimated items; work is allowed only after the client approves with a code (`work_allowed`). Nothing in the Handoff tool server calls `work_allowed` yet, because tasks for changes are not created by the system. Only the changed part is priced; the SRS is not re-versioned automatically.
- **Learning step:** real hours are entered only by an Owner or CSE. Nothing reads them back into the past-project file: a person must edit `data/past_projects.toml`. The "update rates" note needs 5 or more projects, 80% of errors in one direction, and an average error of 15% or more (settings). Rates are never changed by code.
- **Overrun alerts:** amber 75%, red 90%, stop 100%; burn gap 10 and 20 points; unpriced work 3% and 5% (all settings). Hours and percent done are typed by a person; the system cannot see real progress. At 100% work is reported as blocked, but only code that asks `work_blocked` stops; no tool does yet. "Re-estimate at milestones" is **not built**.
- No AI check has been run for the Scope Watcher yet.

## Step 13 limits (control panel)
- **Built:** a local web page (`python -m services.dashboard`, http://127.0.0.1:8703/) with login (password plus phone code), idle logout, safe cookie, a check code on every change, and a refusal of any non-local address. It shows: stages of cases, the approval queue (open one to read it, see changes, approve or reject), agent status, cost against the caps, security counts, health (one green or red box), alerts, audit timeline, and a daily report. Controls: emergency stop and resume, three modes (normal, safe, maintenance), pause one agent or a team, take over and restart a case, acknowledge alerts, "this answer was wrong" feedback (saved in the database and in `tests/feedback_cases.jsonl`). Buttons shown depend on the role, but every action is checked again on the server.
- **Safe mode** only stops what could leave without a person: the fixed day-3 and day-7 reminders. Everything else already needs a human approval. **Maintenance mode** leaves new mail waiting in the inbox (nothing is lost or read). The neutral "we are being maintained" reply exists as a template (`maintenance_notice`) but **is not sent by the system**, because the first message to an address must be approved by a person.
- **Watchdog** (`shared/management/watchdog.py`) must be called (nothing runs it on a timer yet): it moves the system to safe mode when cost, errors, attacks, or a broken audit chain pass the limits in `config/management.toml`, and raises alerts for stuck cases and silent agents. It never resumes by itself. Alerts show on the dashboard; **the email alert is not built** (a `notify` hook is ready; it needs the real Gmail, step 11 part 2). "Errors" and "attacks" are counted from audit records named `error...`, quarantined emails, and refused permission checks; code that fails does not yet write `error` records everywhere, so the error count may be low. "Silent agent" can raise false alerts for agents that simply had nothing to do.
- **Client rights** (`shared/management/client_rights.py`): see the data (logged) and delete it (a second Owner approves, password re-entered). It blanks the address, held emails, discovery facts, drafts, SRS data, change text, and scope text, and stops the case. **Not covered:** raw email copies in the `processed` folder (not tied to a case number), the proposal PDFs on disk, and any data in the handoff GitHub repo. There is **no dashboard button yet** for client rights (code and tests only). "Stop" reply handling still needs a person to run this.
- **Not built from spec section 23:** editing settings, price list, catalog, and prompts from the screen (versioned, four-eyes, rollback); model switch after tests; budget changes from the screen (caps are in `config/settings.toml`, the 80% warning and hard stop already work); block list screen (a method exists, no button); agent "version" on the status screen; case search by agent/date, "explain a decision", replay, and export; the weekly cleanup of expired data (16.2) and the daily automatic integrity check on a timer (the check runs inside each Watchdog pass); restart "from a saved step" only lifts the pause, so the case carries on where the existing records say (sent mail is recorded once, so nothing is sent twice). The screens are plain HTML and were not looked at by a person in a browser.
- Staff 2FA uses the existing phone-code login. The dashboard talks over plain http on this computer only.

## Handover (4 Dec 2026)
- Mir handed the project to Ayan after step 13. Ayan continues by hand without Claude Code. Tested on Python 3.13.5 as well as 3.14.9.
- Deadline: submit Tuesday, viva Wednesday. Remaining work is cut to fit; every cut is listed below.

