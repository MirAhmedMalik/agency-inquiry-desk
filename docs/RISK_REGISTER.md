# Risk register: Agency Inquiry Desk

Scores: L = low, M = medium, H = high. "Before" = without our fix, "After" = with it (proposal, to be reviewed at each milestone).
"Proving test" is a test file in tests\ (matched by name). "Not tested" means no automatic test exists; see the report for what was done instead.
Owner of all risks: (set a name).

## System risks
| ID | Risk | Before | Protection | Proving test | After |
|---|---|---|---|---|---|
| R-01 | Prompt injection through an email | H | Input Guard, injection patterns, sender check | test_attack_scripts.py, test_attacks_intake.py, test_intake.py | M |
| R-02 | Agent makes up a solution, price or promise | H | Price list, evidence-based estimate, bad prices blocked | test_money.py | M |
| R-03 | Private data leaks or crosses clients | H | Personal details hidden in logs | test_audit.py (log only). Cross-client isolation: not tested | M |
| R-04 | Wrong matching | M | Matching with evidence, accuracy measured (18/19 on the daily report) | test_matching.py | M |
| R-05 | Agent acts without approval | H | Approval bound to the exact content, code works once | test_approvals.py, test_srs_approval.py | L |
| R-06 | Costs run away | H | Caps checked before every call (total, daily, per case) | test_llm.py | L |
| R-07 | Free LLM changes, fails or hits its limit | M | Fallback order, failing model rests, replay mode | test_llm.py | M |
| R-08 | Client approves something they did not mean | M | Plain-language SRS, client code | test_plain_srs.py, test_srs_client_approved.py | M |
| R-09 | Bad SRS passes QA | M | QA and Ops sign-offs, review runner | test_review_runner.py, test_srs_approval.py | M |
| R-10 | Logs lost or changed | H | Hash-chained audit log | test_audit.py | L |
| R-11 | Hidden instructions in attachments, links, pages | M | Not tested, see report | not tested | M |
| R-12 | One agent tricks another, fake agent message | H | Signed messages, fixed message types, expiry | test_a2a.py | L |
| R-13 | Someone pretends to be a client or staff | M | Staff login with password and phone code, client code works once | test_auth.py, test_approvals.py | L |
| R-14 | Bad data in the catalog or past projects | M | Not tested, see report | not tested | M |
| R-15 | Viruses or phishing links in emails | M | Not tested, see report | not tested | M |
| R-16 | Email loops and floods | M | Not tested, see report | not tested | M |
| R-17 | Stolen or weak staff passwords | H | Phone code, lockout after wrong tries, session timeout | test_auth.py | L |
| R-18 | Tool used wrongly or with too much access | M | Handoff needs approval; real tools not yet connected (fake GitHub and Calendar) | test_handoff.py, test_handoff_run.py | M |
| R-19 | Checker uses the same model as the writer | M | Model lists share nothing (config\settings.toml) | not tested | L |
| R-20 | Rude, biased or misleading wording | M | Not tested, see report | not tested | M |
| R-21 | Client does not know it is an AI | M | Not tested, see report | not tested | M |
| R-22 | Proposal treated as a legal promise | M | Not tested, see report | not tested | M |
| R-23 | Approvers click yes without reading | M | Page shows exactly what is approved; approval refused if the content changed | test_approvals.py | M |
| R-24 | Staff misuse their access | M | Role table, viewing the audit is itself logged | test_auth.py, test_audit.py | L |
| R-25 | Client gives wrong information, hidden need missed | M | Discovery rounds, assumptions listed in the SRS | test_discovery.py, 20 dev clients check | M |
| R-26 | Free LLM provider keeps what we send | M | Fake data only | not tested | M |
| R-27 | Keys and passwords in the repo or logs | H | Secret scan on commit, secrets hidden in logs | test_secret_scan.py, test_audit.py | L |
| R-28 | Personal data stays in logs, no deletion | M | Personal details hidden. Deleting one client's data: not tested | test_audit.py | M |
| R-29 | Local data protection rules not followed | M | Not tested, see report | not tested | M |
| R-30 | Crash midway, step repeated or half done | M | Retry loop, repeated message ids ignored | test_back_office_retry.py, test_kill_recovery.py, test_a2a.py | M |
| R-31 | Agents loop and burn money | M | Round limits, cost caps | test_discovery.py, test_llm.py | L |
| R-32 | Emergency stop does not reach every agent | H | Stop, pause, take over, restart | test_management.py, test_a2a.py | L |
| R-33 | Gmail or GitHub limits, expired logins | H | Not yet connected (fakes). Real accounts are planned | not tested | H |
| R-34 | Libraries with security holes or fake packages | M | Pinned requirements.lock | not tested | M |
| R-35 | Catalog goes out of date | M | Not tested, see report | not tested | M |
| R-36 | Answers change after a model or prompt change | M | Model recorded per call, replay of recorded answers (20 of 20 dev clients same) | test_llm.py | M |
| R-37 | Wrong price reaches a client | H | Price list check, hours checked against evidence | test_money.py | M |

## Project risks
| ID | Risk | Before | Handling | After |
|---|---|---|---|---|
| R-38 | Free LLM limits too small for testing | H | Record runs in batches, replay afterwards, spare keys from other projects | M |
| R-39 | Laptop too weak for the demo | M | Demo page and dashboard run without a key | L |
| R-40 | No real SRS sample (we invent one) | M | Stated in the report | M |
| R-41 | Too much scope for the time | H | Fixed deadline Tue 8 Dec; extra-request simulation moved to future work | M |
| R-42 | Tests unrealistic (simulated clients and judge are AI) | M | Hidden test clients, sealed set, stated in the report | M |
| R-43 | Demo-day failure (internet, limit, crash) | H | Demo page and recordings need no internet or key (test_build_demo.py, test_demo_dashboard.py) | L |
| R-44 | Only two people | M | Handoff file docs\CURRENT_STATE.md | M |
| R-45 | Wrong assumption about the real process | M | Stated in the report | M |
| R-46 | Fewer LLM test runs, bug found late | M | Accepted, written in the report | M |
| R-47 | Phone or WhatsApp clients not served | L | Known limit: email only | L |
| R-48 | Shared Claude plan runs out | M | Work by hand in PowerShell, handoff file | M |