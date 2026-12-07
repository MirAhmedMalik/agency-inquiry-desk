# Human tests (spec 26.1 item 7)

Status: NOT RUN. The script and sheet are ready, but no sessions were held (decision of the student, 7 Dec 2026, because of the deadline). No results exist.

## Rules
- Fake data only. No names, phone numbers or emails of the testers are kept. Use T1, T2, T3.
- Cost 0 USD. No AI call: replay mode, demo dashboard, recorded journey page.
- Testers get no help during a task. The observer writes down what they say and where they get stuck.
- Testers: 2 or 3 non-technical people (classmates, friends or family) and the supervisor (guest Viewer, tasks 2 and 3 only).
- Read this line to every tester: "We test the system, not you. Nothing you do is wrong. Data is fake."

## Setup (observer, before each session)
1. Close old dashboards, then: .\.venv\Scripts\python.exe scripts\demo_dashboard.py build
2. Start: .\.venv\Scripts\python.exe scripts\demo_dashboard.py start
3. Login code for a user: .\.venv\Scripts\python.exe scripts\demo_dashboard.py code approver (password fake-demo-password-1)
4. Journey page: Start-Process msedge ([Uri](Resolve-Path docs\demo\journey.html).Path).AbsoluteUri

## Tasks (about 15 min per tester)
1. Client email (journey page, steps with the offer and the SRS email). Ask: "In your own words, what would you get and what does it cost?" Then: "Answer the question the client was asked."
2. Dashboard home. Ask: "Where do you see what needs a human? What is C-2 waiting for?" Then approve C-2 as approver.
3. Open the SRS of C-1. Ask: "Underline every word or sentence you do not understand."
4. Solution sheet. Open one PDF from docs\demo\sheets (SOL-01 to SOL-08; give each tester a different one): Start-Process msedge ([Uri](Resolve-Path docs\demo\sheets\SOL-01.pdf).Path).AbsoluteUri
   Ask: "What does the client get, what can they change, what does it cost, what happens next?" Mark unclear words. If a word is flagged by 2 testers, change it in the catalog, re-lock with sheets.lock_all (a person reads first), and rebuild.
5. Wrap-up questions (record the answers):
   a. What was the most unclear thing?
   b. What would make you trust it more?
   c. What would make you trust it less?
   d. Clarity 1 (bad) to 5 (very clear).
   e. Would you send this email to a real client? Why or why not?

## Observer sheet (one per tester)
| Task | Done alone (yes/no) | Minutes | Stuck at | Confusing words | Quote |
|------|---------------------|---------|----------|-----------------|-------|
| 1 | | | | | |
| 2 | | | | | |
| 3 | | | | | |
| 4 | | | | | |

Wrap-up: a __ b __ c __ d __ e __

## Results table (fill after all sessions)
| Tester | Role | Tasks done alone | Clarity (1-5) | Top problem |
|--------|------|------------------|---------------|-------------|
| T1 | | | | |
| T2 | | | | |
| T3 | | | | |
| Supervisor | guest Viewer | | | |

## Fix log (honest list)
| Problem seen | Seen by | Fix made (commit) | Not fixed, why |
|--------------|---------|-------------------|----------------|

## Where results go
- REPORT section 5 (summary) and RESULTS.md (tables).