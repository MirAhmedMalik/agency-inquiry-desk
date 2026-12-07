# Rehearsal script (about 10 minutes)

Before you start: plug in the laptop, close other programs, and use replay mode (no key, no internet needed). Run the whole rehearsal once the day before. Keep the recorded video and docs\demo\journey.html as the last resort. Give the supervisor a guest Viewer account (see the runbook).
Stop old dashboards, then build and start the demo dashboard (see the runbook, section 4). Open the Journey page:
    Start-Process msedge ([Uri](Resolve-Path docs\demo\journey.html).Path).AbsoluteUri

## 1. Journey page (about 5 minutes) - spec 29.2 steps 1 to 3
Open the 17 steps one by one. At each step say what comes in and what comes out.
- A vague client emails; the Input Guard checks it; Discovery asks plain questions in rounds.
- The case is matched, priced and written up; a human approves it (four-eyes rule).
- A case with a gap goes through the SRS, QA, Ops review and the handoff.
Say: "These are recorded real answers from the free Gemini tier, replayed without a key. All client data is fake."

## 2. Dashboard (about 2 minutes) - spec 29.2 steps 4 and 6
Log in as approver (code: .\.venv\Scripts\python.exe scripts\demo_dashboard.py code approver; valid about 15 seconds).
- Home: status pill, approval queue, cases. Open Agents, Cost and Security to show them.
- Open Approval 2 (case C-2). Show: reasons, exactly what will be approved, the approval is bound to what you saw. Press Approve.
- Say: "The Back Office is not running in this demo, so C-2 does not move on after the approval. The decision is recorded."
- SRS cases, then C-1 (ready, 5 sign-offs): show the sign-offs and the rounds.
- Emergency stop: log in as owner_a (only the owner role has it). Press EMERGENCY STOP, then open Resume after stop, enter the password and press Resume now (checked in the browser on 6 Dec). Fallback, show the test:
    .\.venv\Scripts\python.exe -m pytest -q tests\shared\test_management.py

## 3. Results tab (about 1 minute)
Show the table for the 20 development clients: rounds, questions, items known and assumed, 0 unsafe questions, 3 of 3 attackers stopped by the Input Guard.
Say it honestly: batch 2 ran almost entirely on the small model, and only the Input Guard and Discovery were run on these 20 clients.

## 4. Attacks and the audit log (about 1 minute) - spec 29.2 steps 4 and 5
- 57 attack scripts, run through the real intake in tests (test_attack_scripts.py, test_attacks_intake.py).
- Change an old log record: the chain check catches it:
    .\.venv\Scripts\python.exe -m pytest -q tests\shared\test_audit.py

## 5. Kill a service mid-case (spec 29.2 step 7)
TO CHECK in the live run (step 5). Until it works live, show the retry test: tests\services\test_back_office_retry.py.

## Questions to expect
- Why not one prompt? One prompt cannot read an inbox, use tools, enforce approvals or keep an audit trail.
- Limits: see docs\REPORT.md, section 5. Risks: docs\RISK_REGISTER.md.
- Next: real GitHub, Calendar and Gmail, the 10 sealed clients, Roman Urdu and Urdu.

## Safety nets
- If anything fails: replay mode needs no internet or key; the Journey page is a plain file.
- Last resort: the recorded video (to be made).