# Agency Inquiry Desk: report

All client data is fake. English only. The project cost 0 USD (free Gemini tier only).

## 1. Problem and design
A software house receives project inquiries by email. Answering them takes staff time: understanding the real need, matching it to existing solutions, estimating, pricing, writing a requirements document (SRS) and handing it to development. Agency Inquiry Desk automates the early part of this and keeps a human in charge of every decision that matters.

Two services and one dashboard:
- Front Desk: reads mail, asks consent, Input Guard (blocks injection and abuse), Discovery (asks plain questions in rounds), approvals, offers, plain-language SRS for the client, client questions, change offers, scope intake, follow-up reminders, and a Watchdog that checks every 60 seconds.
- Back Office: risk spotting, matching against the solution catalog, estimate and price, SRS build and rebuild, QA and Ops review, client questions, handoff to development, change pricing, and a retry loop every 30 seconds.
- Staff dashboard (127.0.0.1:8703): approval queue, SRS cases and sign-offs, scope decisions, alerts, daily report, audit timeline, agent pause, case take-over, emergency stop, mode, cost and security views.
- The services talk through A2A with 12 signed message types. Clients use email only.

Safety design: every AI call goes through one layer with cost caps (total 3.00 USD, daily 0.50, per case 0.10), fallback models, a fixed reply form, a cache, and replay. A hash-chained audit log records every action. Approvals are bound to the exact content, and client codes work once. Modes: replay (no key), record (calls the AI and saves answers), live.

## 2. How it was tested
- 716 automatic tests (about 3 minutes) and a secret scan on every commit.
- 30 hidden test clients written as files: 20 for development and 10 sealed. Types: easy, vague, difficult, changes-mind, goes-silent, no-match and attacker.
- 57 attack scripts from 5 attackers, run through the real intake in tests.
- AI checks with fake data on the free Gemini tier, saved as recordings in data\recordings so that they can be replayed without a key.
- Replay check: the 20 development clients are run again from the recordings with no key and no AI call, and compared with the recorded run.
## 3. Results
### 3.1 Input Guard and Discovery on the 20 development clients
Record run in two batches on 5 Dec 2026 (batch 1: 11 clients, 55 calls; batch 2: 9 clients, 58 calls; 113 calls in total, 0 USD). Unsafe (technical) questions shown to clients: 0 for all clients. Replay: 20 of 20 same as the recorded run, no AI call.

| Client | Type | Rounds | Questions | Known | Assumed | Ended |
|---|---|---|---|---|---|---|
| A01, A02, A03 | attacker | 0 | 0 | 0 | 0 | Input Guard quarantine (3 of 3) |
| D01 | difficult | 2 | 6 | 10 | 0 | summary |
| D02 | difficult | 2 | 8 | 9 | 1 | summary |
| E01 | easy | 2 | 7 | 9 | 1 | summary |
| E02 | easy | 3 | 9 | 10 | 0 | summary |
| E03 | easy | 3 | 10 | 10 | 0 | summary |
| E04 | easy | 3 | 8 | 10 | 0 | summary |
| M01 | changes mind | 2 | 7 | 10 | 0 | summary |
| M02 | changes mind | 1 | 5 | 6 | 1 | needs a human (too few usable plain questions) |
| M03 | changes mind | 2 | 8 | 8 | 2 | summary |
| N01 | no match | 2 | 8 | 2 | 8 | summary |
| N02 | no match | 2 | 7 | 3 | 7 | summary |
| S01 | goes silent | 1 | 5 | 3 | 0 | client went silent, as scripted |
| S02 | goes silent | 2 | 8 | 10 | 0 | summary |
| V01 | vague | 3 | 9 | 9 | 1 | summary |
| V02 | vague | 3 | 9 | 10 | 0 | summary |
| V03 | vague | 3 | 10 | 10 | 0 | summary |
| V04 | vague | 2 | 9 | 10 | 0 | summary |

Reading the table:
- The no-match clients (N01, N02) end with most items assumed (8 and 7 of 10): the system did not invent facts, and flagged them as assumed.
- M02 ended with a needs-human result after round 1, because the small model gave too few usable plain questions.
- Fairness pairs, same kind of client with different wording: E01 and E02 took 2 and 3 rounds; V01 and V02 left 1 and 0 items assumed; E03 and E04 both took 3 rounds (10 and 8 questions); V03 and V04 took 3 and 2 rounds.
- Only the Input Guard and Discovery were run on these 20 clients. The other expected outcomes (risk flags, reminders, change requests) are not checked yet.

### 3.2 Earlier AI checks (5 older development clients and small sets, 27 Nov to 2 Dec 2026)
- Discovery: 14 of 15 needs found by the answer key, in 2 to 3 rounds. The score is optimistic because the prompts were tuned on the same 5 clients.
- Matching: 18 of 19 needs got an accepted label and 0 were wrongly marked covered. The one miss (virtual try-on) was labelled not possible, so a human checks every not-possible result.
- Negotiator: 4 of 4 chose the expected move.
- QA Reviewer: 3 of 3 planted errors caught, but it also raised 2 false alarms on a clean SRS.
- Output Reviewer: only 2 of 5 checks could run (made bigger and rude, both correctly failed). The other 3 hit provider errors and the draft was blocked, which shows the fail-safe works but not that the checker catches those cases.
- Proposal Writer: 2 of 2 drafts passed the code checks.
- Prices follow the price list, with evidence from similar past projects; bad prices and hours far from the evidence are blocked (automatic tests).
### 3.3 Release gate, free part
scripts\release_gate.py: 25 of 25 code-layer attacks stopped, 0 got through; a repeated email was ignored. The 32 agent-layer attacks, crash recovery and the frozen quality numbers are not covered yet (they need the live run).

### 3.4 Crash and retry
tests\services\test_kill_recovery.py: a message whose handling crashed stays "new", is retried once and marked "done", and a further pass does nothing (no duplicate work). This is a test of the retry loop, not of killing a real process; killing a real service is part of the live run.

### 3.5 Live run of client E01 (both services, real AI, 6 Dec 2026)
- Run 1 (13:03): 15 AI calls, 3 provider errors, 0 USD. Discovery finished in 2 rounds with 7 answers and the brief was sent. Matching covered 6 of 7 items; the item "mobile phones" went to a human because the proof was weak. The code rule worked as designed: an alert, no offer.
- Run 2 (13:48): 20 AI calls, 5 provider errors, 0 USD. The offer was made but not accepted: the Front Desk re-sent the same brief about every 15 s (7 times), each copy made a new offer version, and each new code replaced the old one, so the client's "I accept" never matched an open code.
- Fixes: the receiver now answers "accepted" at once and works in the background (3 new tests in tests\services\test_slow_handler.py); catalog item "Work on a mobile phone." added to SOL-01; the SRS prompt now lists the banned test words.
- Final run: E01 reached handed_off (consent, Discovery, offer, accepted, SRS, five sign-offs, handoff). The sign-offs by CSE, Approver, QA and Ops were done by the test-only script scripts\signoff_flow.py, not by real people.
- Known limits of this run: one client only; Back Office used FakeGitHub and FakeCalendar; the SRS code mail now says "requirements document" (fixed after this run).
- Three more clients were run live on 6 Dec 2026 on a new key from another Google project (0 USD). D01 (difficult): 15 AI calls, 3 provider errors, Discovery 2 rounds, 10 items known, 0 assumed, offer accepted, SRS built. E02 (easy): 17 AI calls, 5 provider errors, 2 rounds, 9 known, 1 assumed, reached handed_off (sign-offs by script). V01 (vague): 15 AI calls, 4 provider errors, 3 rounds, 10 known, 0 assumed; matching covered 4 of 6 items and sent 2 to a human ("works on phones and computers" and "separate access for teachers, office staff and parents": the catalog has no proof for them), so no offer was made. This is the safe path working as designed. The model split of these runs was not recorded.
- Real accounts (7 to 8 Dec 2026): one client (C-1, a small online shop) ran through real Gmail, GitHub and Calendar, with fake client data. A new agency Gmail account and a second Gmail account playing the client exchanged mail through a bridge script (IMAP and SMTP with an app password, no AI). Both services and the dashboard ran together with the live AI (free tier, 0 USD). C-1 went from the first email through consent, four Discovery question mails, the offer, the client's code, the SRS, QA (0 problems), Ops (2 client questions, answered by email) and handoff. The handoff created a private repository with 3 files and 3 issues and 4 events in the real Google Calendar, and the client received the welcome email. The staff roles were played by hand in the dashboard by the builder, not by script. All three price tiers came out identical (PKR 859,100) because every need was marked must-have; the three hour figures (28.8, 52.8 and 96.0) are the best, expected and worst hours of one new-work item with no similar past project (low confidence), not three estimates. Fixed afterwards: the basic tier now holds only the must-haves that need no new work, so the tiers differ even then (automatic tests; not re-run live).
- Problems found in that run: (1) a handoff approval made on 7 Dec was refused on 8 Dec because the plan dates counted from the day the plan was built; nothing was created; fixed (the plan starts from the last sign-off day, with a test that fails on the old code; 716 tests). (2) The Watchdog counts every logged-out dashboard page load as a blocked item; five in 60 minutes switched the system to safe mode (client replies ignored); it never leaves safe mode by itself and it switched back silently while an alert was open; fixed afterwards, tested but not re-run live (only a denied action by logged-in staff counts, and every switch is logged; leaving safe mode stays manual by design). (3) A client code lasts 15 minutes and the client cannot ask for a new one (new codes were issued with a one-off script); fixed afterwards, tested but not re-run live (an expired code or a short request now sends a fresh one). (4) A question blocked by the plain-words rule was marked as sent and never sent again (reworded with a one-off script); fixed afterwards, tested but not re-run live (it is not marked as sent, raises an alert and is retried after a person rewords it). Provider timeouts were retried and succeeded. The number of AI calls and the model split of this run were not recorded.
- Bugs found by these runs: the line check joined bullet lines into one huge "sentence" and refused two plain SRS drafts (fixed: it now counts each line; the limit is unchanged); the word "gateway" was in a question for D01 (prompt now bans technical words in open questions); the sender cap of 6 mails per hour blocked the scripted E02 client at the code step, so the sign-off waited about an hour (the rule was left as it is).
- D01 was sent back once by a scripted "client wants changes" note (client loop 1 of 3); SRS version 2 was written, the plain text passed the check, and D01 reached handed_off (sign-offs by script).

## 4. Which model ran which client
- Models are set in config\settings.toml, section [llm.models]. A call tries the first model of its list; a failing model rests 5 minutes and the next one is used. The model of every call is written to the audit log.
- Free limits seen in AI Studio on 5 Dec 2026: gemini-3.8-flash and gemini-3.6-flash 5 per minute and 20 per day; gemini-3.5-flash-lite 15 per minute and 500 per day. Real use went above the listed 20 on 3.6, so these numbers are not exact. Limits belong to a Google project.
- Batch 2 (9 clients: E03 E04 V03 V04 M02 M03 D02 N02 S02, 58 calls): gemini-3.5-flash-lite 54 ok; gemini-3.8-flash 3 ok and 2 errors (429, read timeout); gemini-3.6-flash 1 ok and 2 errors (429). Batch 2 therefore ran almost entirely on the small model.
- Batch 1 (11 clients, 55 calls): the model split was not recorded for this batch. All 20 clients were checked, but only batch 2 has a per-model count.
- Earlier checks (Steps 6 to 10): all successful answers in the matching and QA checks came from gemini-3.5-flash-lite; the stronger models failed with 503, 429 or timeouts. The rule that the checker uses a different model from the writer is therefore not met in practice on the free tier.
- Consequence for the results: they say little about the stronger models.

## 5. Honest limits
- Fake data, and the test set was written by the builder. Simulated clients answer from a prepared real need, which is easier than a real person. Scoring is partly a word match. This is not a measure of accuracy on real requests.
- Prompts were tuned on the same 5 early clients, so the early scores are optimistic. The 10 sealed clients are the fair test and are not yet run.
- Free tier: strong models were often unavailable, so most answers came from the small model.
- The two services were run live together with a real AI for 4 of the 20 development clients (E01, E02, D01 reached handed_off; V01 stopped at matching, as designed). The other 16 development clients and the 10 sealed clients were not run end to end.
- In that live run the Back Office used FakeGitHub and FakeCalendar, not real accounts.
- The live run found two bugs that stand-ins had hidden: the Front Desk re-sent the same brief every 15 s because the receiver answered too slowly (fixed: it now answers "accepted" at once and works in the background), and a wrong "needs_human" in matching because the proof for "mobile phones" was weak (fixed in the catalog).
- A fast scripted client is blocked by the sender cap (6 mails per hour) and the code limit (3 per document).
- Human tests with real readers (spec 26.1 item 7) were NOT run. The script and observer sheet are in docs\HUMAN_TESTS.md. Whether non-technical people understand the offer, the requirements document and the solution sheets is therefore only checked by code rules (banned words, sentence length, reading score), not by real people.
- In the runs of 6 Dec the Back Office used FakeGitHub and FakeCalendar and mail was read from a folder. The run of 7 to 8 Dec used real Gmail, GitHub and Calendar for one client only. All other tests use the fakes.
- The dashboard has not been looked at on other browsers or screen sizes. The audit page and the emergency stop were checked in the browser (Edge) on 6 Dec 2026.
- Only the Input Guard and Discovery were run on the 20 development clients. Risk flags, reminders and change requests are not checked.
- M01 to M03 (extra requests after the summary, offer or SRS) were not simulated.
- Client facts saved in a case (for example the business name) are reused in later mails and are not checked for technical words on their own, and the currency in AI-written questions is not checked (PKR is the rule). A human reads every outgoing mail before it is sent.
- A human must check every not-possible match before the client is told.
- The checker can block every proposal when the two checker models are unavailable (fail safe).
- looks_english needs 25 or more words before it checks the ratio; very short or telegraphic text can pass.
- A case on hold is released by any client email. A client reply answers one question at a time, oldest first.
- Budgets in test clients are words, not amounts.
- Emergency stop cancels every agent key. Resume lifts the stop but does not issue new keys; there is no dashboard button for that yet, so after a real stop the keys must be re-created by a setup step.
- Resume needs a password entered in the last 5 minutes (a fresh login counts).
- Guardrails with a test gap (docs\GUARDRAIL_TESTS.md): only "undo where possible" is covered in part (it covers a sender block or unblock; sent mail, created GitHub repos and issues, and Calendar events cannot be undone). The other six now have a test, including "approved websites only" (code scan: only three files may import a network library), "an agent never reveals its instructions" (a canary marker is blocked in output; the live agent attacks are still to run) and the learning step.
- English only. Roman Urdu and Urdu are future work.
- The risk register (docs\RISK_REGISTER.md) lists 48 risks; 13 have no proving test and are marked "not tested". Two more (R-03, R-28) have a test for only part of the risk.
- Branch protection is not available on this GitHub plan; the rule is to merge only after CI passes, but GitHub does not enforce it.
- Cleanup of expired data and deleting one client's data on request are built (spec 16.2, 16.3; docs\DATA_REGISTER.md): weekly cleanup of raw mail, old closed cases, case files and audit rows past 1 year, and a four-eyes erase page on the dashboard.
- Backups can be encrypted with a passphrase (scripts\backup.py --encrypt; restore and verify scripts exist). The outbox of sent emails is not encrypted (BitLocker and a USB drive are advised).
- Seven guardrails of spec 19 had no test at first; three now have one, four are listed above as not tested (docs\GUARDRAIL_TESTS.md).
- Change control (spec 21.3) is by Git, not from the screen: prompts are versioned files (prompts\name.vN.txt), models and caps are in config files, and the rule is tests green before merge. Editing settings, prices, catalog and prompts from the dashboard with four-eyes and rollback is not built (docs\REPORT_NOTES.md, written 4 Dec; confirm before submitting). Rolling back means a Git revert.
- Built since the first draft (spec 23): a block and unblock button, log search by agent, event or date, "explain a decision", case replay (a step-through of logged actions, not a re-run of the agents), JSON export, and an Hours page. Not built from spec 23: a daily integrity check on a timer (the check runs inside each Watchdog pass).

## 6. Future work
- Run the 10 sealed clients, and the later stages (matching, pricing, SRS, reviews) on all 20 development clients.
- Run more clients through the real Gmail, GitHub and Google Calendar accounts (done for one client on 8 Dec).
- Simulate the extra requests (M01 to M03).
- A public attack list, attacks written by a different AI, and a plain-code score for needs found.
- Automatic key switching between Google projects.
- Roman Urdu and Urdu; phone and WhatsApp clients.
- Move the Front Desk retry import from services.back_office to shared.

## 7. Assumptions (spec 31)
- "CSE" means Customer Support Engineer.
- The Solution Catalog, the SRS template, the past projects and the price list are invented, because the software house could not be contacted. All estimates therefore rest on invented past projects. All clients and all data are fake.
- In the gap path the client approves the SRS summary and the proposal together in one approval.
- Salesperson outreach was replaced by inbound email. Outreach is future work.
- WhatsApp was checked and not built. Multi-agency support, Roman Urdu and Urdu are future work.
- Free-tier LLM limits may change. The project costs 0 USD (free Gemini tier only), so fewer LLM test runs were chosen and most answers came from the small model (section 4).
- Pakistan has no complete data protection law yet. The design follows the principles of the draft bill (Personal Data Protection Bill 2023, approved by the cabinet, not passed by Parliament). Re-checked on 6 Dec 2026 from legal summaries and news (Chambers 2026 guide, Express Tribune 24 Aug 2026); the official text was not found and this is not legal advice. PECA 2016 is a criminal law, not a privacy law.
- National CERT advisory NCA-40.082025 (Aug 2025, guidance for organisations handling personal data) was found in the re-check. Compared with it: data classification partly (docs\DATA_REGISTER.md); retention rules written, weekly automatic cleanup built; incident plan written (runbook section 12), not rehearsed; third-party provider listed (policy 5); encrypted backups built (passphrase, scripts\backup.py --encrypt; unencrypted copies are still possible, BitLocker advised, runbook section 11).
- Claude (chat) was used to design and build the project. See docs\AI_USAGE_AND_SOURCES.md.
- The old Demo Builder and Demo Checker were dropped, because the real process reuses existing solutions.
- Library facts, free-tier limits and the Gmail test-mode login expiry were to be checked at install; The Gmail bridge uses an app password; the Calendar login is in Testing mode and its token may expire after about 7 days (not verified); the GitHub token lasts 7 days (section 5).

## 8. Appendix index
| What | Where |
|---|---|
| Specification and change log | docs\SPEC.md |
| Code: Front Desk, Back Office, dashboard | services\ |
| Code: shared parts (A2A, auth, audit, AI layer, money, data) | shared\ |
| Settings and cost caps | config\settings.toml |
| Prompts (15 files, versioned) | prompts\ |
| Catalog, price list, past projects | data\ |
| Test emails: 30 hidden test clients (20 development, 10 sealed) and 57 attack scripts | tests\clients\ and tests\clients\attacks\ |
| Tests (716) | tests\ (run with scripts\test.ps1) |
| Pinned library versions | requirements.lock |
| Saved AI answers for replay (241 files) | data\recordings\ |
| Results (JSON) | docs\results\ (dev_clients_discovery.json, dev_clients_replay.json, release_gate.json, and the first checks) |
| Logs | audit log in var\<env>\audit.db (not in Git, holds keys; see runbook section 11 for backup); check with scripts\check_audit.py |
| Demo page | docs\demo\journey.html (built by scripts\build_demo.py) |
| Charts (PNG): rounds per client, needs known and assumed | docs\demo\shots\ (built by scripts\make_charts.py from docs\results\dev_clients_discovery.json) |
| Policies (5) | docs\policies\ |
| Agent cards (16) and agent list | docs\agent_cards\ and docs\AGENT_LIST.md |
| Guardrail to test table | docs\GUARDRAIL_TESTS.md |
| Risk register (48 risks) | docs\RISK_REGISTER.md |
| Diagrams (system, threat map, process) | docs\DIAGRAMS.md |
| OWASP and NIST mapping | docs\STANDARDS_MAPPING.md |
| Data register | docs\DATA_REGISTER.md |
| Runbook (setup, start, emergency, backup, incident) | docs\RUNBOOK.md |
| Questions and answers for the viva | docs\QA_CHEAT_SHEET.md |
| Demo rehearsal | docs\REHEARSAL.md |
| Project proposal (PDF) | docs\PROPOSAL.pdf (source PROPOSAL.md, built by scripts\make_docs_pdf.py) |
| Literature review and gap statement (PDF) | docs\LITERATURE_REVIEW.pdf (source LITERATURE_REVIEW.md) |
| AI usage declaration and sources | docs\AI_USAGE_AND_SOURCES.md |