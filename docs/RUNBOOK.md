# Runbook: Agency Inquiry Desk

Short guide for the person on duty. All client data is fake. English only.

## 1. Setup (once, safe to repeat)
    .\scripts\setup.ps1
Creates the virtual environment, installs libraries, copies .env.example to .env if there is no .env, turns on the secret scan hooks, creates the databases and the sample data.

## 2. Settings
Settings come from environment variables first, then the .env file.
- APP_ENV: dev, test or demo (default dev). The scripted approver only works with APP_ENV=test.
- LLM_MODE: replay, live or record (default replay).
  - replay: no key, no AI call, answers come from data\recordings.
  - record: calls the AI and saves the answers.
  - live: calls the AI.
- GEMINI_API_KEY lives in .env only. It is never pasted into chat, documents or commits (the secret scan blocks it).

## 3. Cost rules (config\settings.toml, checked before every AI call)
- Total cap 3.00 USD, daily cap 0.50, per case 0.10. Warning at 80 percent of any cap.
- The project must cost 0 USD: free Gemini tier only, never billing.
- Free limits belong to a Google project. A spare key must come from a different project.

## 4. Start and stop
Each service is a Python module run from D:\agency-inquiry-desk with the virtual environment:
    .\.venv\Scripts\python.exe -m services.front_desk
    .\.venv\Scripts\python.exe -m services.back_office
    .\.venv\Scripts\python.exe -m services.dashboard
- The dashboard listens on http://127.0.0.1:8703 (this computer only).
- Stop a service with Ctrl+C in its window.
- Stop every old dashboard (port 8703 stays taken otherwise):
    Get-CimInstance Win32_Process -Filter "Name='python.exe'" | Where-Object { $_.CommandLine -match 'services\.dashboard|demo_dashboard\.py start' } | ForEach-Object { Stop-Process -Id $_.ProcessId -Force }
- Ports (services\common.py): Front Desk 8701, Back Office 8702, dashboard 8703.
- scripts\run.ps1 runs scripts\run_demo.py: it starts both services, passes fake messages between them, then stops them.

## 5. Staff login
Open http://127.0.0.1:8703. Enter name, password and the code from the phone. The code is valid for about 15 seconds.

## 6. Daily work on the dashboard
- Home: status pill (green = all fine, red = problems listed), Alerts (shown only when there is one), Approval queue, Cases.
- Approval: Approval queue, Open. Read exactly what will be approved. Approve, or Reject with a reason. Approve is bound to the content hash you saw: if the content changed, it is refused.
- SRS cases (/srs): state, rounds used, sign-offs (closed section), questions and answers. Sign-off buttons depend on the state and on your permission.
- Scope requests (/scope): choose included, goodwill, change_order or declined. Goodwill and declined need a reason.
- Daily report (/report) and Audit timeline (/audit, needs read_audit; looking is itself logged).
- Cases, Manage: Take over (reason needed) or Restart a case.
- Agents (closed section), Manage: Pause or Unpause one agent (reason needed to pause).

## 7. Emergency
- Stop everything: EMERGENCY STOP on the home page, give a reason.
- Resume: Resume after stop. The password must have been entered in the last 5 minutes (a fresh login counts; otherwise use Confirm password first). Resume does not issue new agent keys: after a stop they stay cancelled until re-created (see the key output in the notes).
- Mode (closed section): normal, safe or maintenance, with a reason.
- A case that needs a human is shown in Alerts. Use Take over, then decide.

## 8. Change the AI key
Run the hidden Read-Host block that rewrites the GEMINI_API_KEY line in .env. Never type the key into chat. Models and their fallback order are in config\settings.toml, section [llm.models]. A failing model rests 5 minutes.

## 9. Checks
- All tests (about 3 minutes, includes the secret scan): .\scripts\test.ps1
- Replay check of the 20 dev clients (no key, no AI call): .\.venv\Scripts\python.exe scripts\run_dev_clients_replay.py
- Demo page (no key): .\.venv\Scripts\python.exe scripts\build_demo.py --tests 716
- Demo dashboard: scripts\demo_dashboard.py with build, start or code <user>. Close the dashboard window before a rebuild.

## 10. Known limits (see the report)
- The Back Office uses the real GitHub and Calendar only when their credentials exist (section "Real accounts" at the end); otherwise it uses FakeGitHub and FakeCalendar and a finished handoff creates nothing real.
- Clients use email only. English only.
## 11. Backup and restore (spec 21.12 and 16.2)
What is backed up: audit.db, audit.checkpoint, audit.key, field.key, main.db and keys\*.key of the current environment (var\<env>). The checkpoint is needed: without it the audit chain check on the copy fails.
Back up (dry run first, then copy):
    .\.venv\Scripts\python.exe scripts\backup.py
    .\.venv\Scripts\python.exe scripts\backup.py --yes
The copy goes to backups\<env>-<time>\ (ignored by Git, because it holds keys) with manifest.json. Every file is read back and checked by SHA-256. Then copy the folder to the USB drive.
Restore (stop Front Desk, Back Office and the dashboard first):
    1. Stop the services (section 4).
    2. Copy the files from the chosen backups\ folder back into var\<env>, keeping the sub folder keys\.
    3. Run .\.venv\Scripts\python.exe scripts\check_audit.py to check the audit chain.
    4. Start the services again.
Encrypted copy: run backup.py --encrypt (it asks for a passphrase of at least 12 characters; the passphrase is never stored, so keep it safe). Restore it with scripts\restore_backup.py (same passphrase). Plain copies are not encrypted, so keep those on the USB drive and use BitLocker. Retention (spec 16.2): backups follow the same rules as the data. Check a backup with: .\.venv\Scripts\python.exe scripts\verify_backup.py (file hashes plus the audit chain on the copy).

## 12. Incident (spec 21.7, policy 5)
1. Stop it: EMERGENCY STOP (section 7). Not during a planned live run unless it is a real incident: agent keys stay cancelled afterwards. For a smaller problem set Mode to safe.
2. Limit the damage: open Alerts and use Take over on the case; stop the services (section 4). If a key leaked: delete the key in Google AI Studio, change the key (section 8), run .\.venv\Scripts\python.exe scripts\secret_scan.py.
3. Record it: write what happened, the time and who decided in the decision log (spec 33).
4. Find the cause: the /audit page and .\.venv\Scripts\python.exe scripts\check_audit.py (checks the audit chain).
5. Fix it, then restore from a backup if data was damaged (section 11).
6. Add a test for it and run scripts\test.ps1. The fix is only done when the test is green.

## 13. Retire an agent or delete data (spec 21.15, policy 5)
- Agent: follow "Retirement plan" in docs\policies\5_providers_incidents_retirement.md and update docs\AGENT_LIST.md.
- Data: back up first (section 11). Per-case deletion and automatic cleanup are not built (docs\DATA_REGISTER.md); deleting a whole environment by hand is possible.

## 14. Guest Viewer for the supervisor (spec 29.3)
The demo dashboard (fake data only, folder var\demo, not the real environment) has a fake user named viewer with the Viewer role: it can open the dashboard, the audit page and the reports, and has no buttons (config\permissions.toml).
1. Build the demo data once: .\.venv\Scripts\python.exe scripts\demo_dashboard.py build
2. Start it: .\.venv\Scripts\python.exe scripts\demo_dashboard.py start (opens http://127.0.0.1:8703/)
3. Name: viewer. Password: fake-demo-password-1 (a fake password, valid only for the demo data).
4. The phone code: .\.venv\Scripts\python.exe scripts\demo_dashboard.py code viewer (valid for about 30 seconds; run it again for a new one).
5. Close the dashboard window before a rebuild.

## Real accounts (Gmail, GitHub, Google Calendar)

Used for the live run of 7 to 8 Dec 2026 (fake client data only, free accounts, no billing). No secret is stored in Git. Values live in `.env` (git-ignored) and in `D:\aid-secrets` (outside the repository).

- Gmail: two accounts, one for the agency and one that plays the client. `.env` holds GMAIL_ADDRESS, GMAIL_APP_PASSWORD and GMAIL_CLIENT_ADDRESS. `scripts\gmail_bridge.py` copies unread client mail into `var\<env>\mail\inbox` and sends new files from the outbox to the client (dry run by default; `--yes --loop` runs it every 15 seconds). It makes no AI call. `config\intake.toml` names the agency address and the mail server header it trusts (it is hidden from Git with skip-worktree).
- GitHub: a machine account with a classic token that has only the `repo` scope and lasts 7 days. `.env` holds GITHUB_OWNER and GITHUB_TOKEN. `config\handoff.toml` allowed_owner must equal that account.
- Google Calendar: a Google Cloud project with the Calendar API enabled, consent screen in Testing mode with the agency account as test user, and a Desktop OAuth client. `D:\aid-secrets\google_client.json` and `google_token.json` hold the client and the refresh token (Testing mode tokens may expire after about 7 days, not verified).
- The Back Office reads these when it starts and prints `back office tools: github=... calendar=...`. It uses the real ones only when the credentials exist; otherwise it uses FakeGitHub and FakeCalendar. Restart the Back Office after any change.
- Known traps: a PowerShell window with APP_ENV set overrides `.env`; every logged-out dashboard page load counts as a blocked item for the Watchdog (five in 60 minutes switch to safe mode, and the Watchdog never resumes by itself); a client code lasts 15 minutes; a handoff approval older than the sign-off day plan no longer matters since 8 Dec (the plan starts from the last sign-off day).