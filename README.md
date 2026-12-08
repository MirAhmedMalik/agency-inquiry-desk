# Agency Inquiry Desk

A governed multi-agent system that takes a software house from a client's first email to the handoff to developers.

**AI writes and suggests. Code checks. Humans decide.**

Authors: Ayan bin Moeen (23I-0124), Mir Ahmed (23I-0142). All client data is fake. English only.

## What it does

1. A client emails the agency. Code checks the email, then an Input Guard checks it.
2. The client agrees to data use, answers plain questions, and confirms a summary.
3. The needs are matched against the agency's catalog, then estimated and priced. The Owner approves the price.
4. The client accepts the offer with a one-time code.
5. An SRS (requirements document) is written, then checked and signed off by staff and the client.
6. After human approval, the handoff creates a private GitHub repository, issues, calendar events and a welcome email.
7. After the deal: reminders, change requests and hour-overrun alerts.

Staff approve every client email except two fixed reminder messages.

## Architecture

```text
Client (email)
     |
Front Desk :8701  <-- signed A2A messages -->  Back Office :8702 --> handoff tools (MCP)
     |                                              |                 GitHub, Calendar
     +------------- databases and audit log --------+
                            |
                   Staff dashboard :8703
```

- **Front Desk:** reads client mail, talks to the client, runs follow-ups, the Watchdog and data cleanup.
- **Back Office:** risk, matching, estimate, price, SRS, QA and Ops checks, handoff.
- **A2A:** 12 message types, signed (Ed25519) and time-limited.
- **Dashboard:** approvals, emergency stop and modes, audit search and replay, data erasure.
- **LLM:** Google Gemini free tier, with spending caps. The default is `replay` mode (recorded answers, no key).

Everything listens on this computer only (127.0.0.1).

## Requirements

- Windows 10 PowerShell. Mac and Linux are not tested.
- Git.
- Python 3.13 or 3.14 (tick "Add Python to PATH" when installing).
- No keys and no accounts.

## Run the project, step by step

Run every command in PowerShell from the project folder.

**Step 1. Get the code.**

```powershell
git clone https://github.com/MirAhmedMalik/agency-inquiry-desk.git
```

```powershell
cd agency-inquiry-desk
```

**Step 2. Set up (once).** This makes the virtual environment, installs libraries, creates `.env` and the databases, and builds the sample data.

```powershell
powershell -ExecutionPolicy Bypass -File scripts\setup.ps1
```

**Step 3. Quick check.** This starts the Front Desk and Back Office, sends fake signed messages (one good, one repeated, one changed), shows the result, and stops. No AI is called.

```powershell
powershell -ExecutionPolicy Bypass -File scripts\run.ps1
```

**Step 4. See the staff dashboard with demo data.** Build the demo data (fake staff and two fake cases, kept in `var\demo`). The command prints the user names and the demo password. Running it again deletes and rebuilds `var\demo`.

```powershell
.\.venv\Scripts\python.exe scripts\demo_dashboard.py build
```

```powershell
.\.venv\Scripts\python.exe scripts\demo_dashboard.py start
```

Open http://127.0.0.1:8703/ in a browser.

**Step 5. Log in.** In a second PowerShell window, in the same folder, get the 6-digit code for the user you picked. It changes every 30 seconds.

```powershell
.\.venv\Scripts\python.exe scripts\demo_dashboard.py code approver
```

Enter the user name, the password from step 4 and the code. Case C-2 is waiting in the approval queue. The `viewer` user can look but has no buttons. Press Ctrl+C in the first window to stop.

### Run the services continuously (optional)

Open one PowerShell window for each:

```powershell
.\.venv\Scripts\python.exe -m services.front_desk
```

```powershell
.\.venv\Scripts\python.exe -m services.back_office
```

```powershell
.\.venv\Scripts\python.exe -m services.dashboard
```

For the dashboard on dev data, create the fake dev staff once (the password is in `scripts\dev_staff.py`):

```powershell
.\.venv\Scripts\python.exe scripts\dev_staff.py create
```

```powershell
.\.venv\Scripts\python.exe scripts\dev_staff.py code approver
```

The Front Desk reads `.eml` files from `var\<env>\mail\inbox` and writes replies to `var\<env>\mail\outbox`. In `replay` mode only recorded AI answers are available, so new free-form emails need live mode.

### Replay and demo page (no key)

Open `docs\demo\journey.html` with a double-click to walk through one recorded client journey.

To replay the 20 development clients through the Input Guard and Discovery (this rewrites `docs\results\dev_clients_replay.json`):

```powershell
.\.venv\Scripts\python.exe scripts\run_dev_clients_replay.py
```

### Live mode and real accounts (optional)

Use **fake data only**. Put a free Gemini key in `.env` as `GEMINI_API_KEY` and set `LLM_MODE=live`. Real Gmail, GitHub and Google Calendar need their own test accounts: see `docs\RUNBOOK.md`, section "Real accounts". Never commit `.env`.

## Test

All tests and the secret scan, no key needed (takes a few minutes):

```powershell
powershell -ExecutionPolicy Bypass -File scripts\test.ps1
```

Check that attacks meant for the code layer are stopped (rewrites `docs\results\release_gate.json`):

```powershell
.\.venv\Scripts\python.exe scripts\release_gate.py
```

## Maintenance commands

Check that the audit log has not been tampered with:

```powershell
.\.venv\Scripts\python.exe scripts\check_audit.py
```

Make an encrypted backup (you type a passphrase of at least 12 characters; if you lose it, the backup is lost):

```powershell
.\.venv\Scripts\python.exe scripts\backup.py --yes --encrypt
```

Restore into a new folder (replace the file name), then check it with `scripts\verify_backup.py`:

```powershell
.\.venv\Scripts\python.exe scripts\restore_backup.py backups\NAME.aidbak
```

Delete local dev or test data and start fresh (asks you to confirm):

```powershell
.\.venv\Scripts\python.exe scripts\reset.py
```

## Folders

| Folder | What is inside |
|---|---|
| `services` | Front Desk, Back Office, dashboard |
| `shared` | Security, approvals, audit, A2A, management |
| `mcp_servers` | Handoff tools |
| `prompts`, `config` | Agent prompts and rules |
| `data` | Fake catalog, price data, recordings |
| `tests` | Automated tests and test clients |
| `scripts` | Setup, run, test and maintenance |
| `docs` | Documents |

## Documents

| File | About |
|---|---|
| [docs/REPORT.md](docs/REPORT.md), [docs/REPORT_IEEE.pdf](docs/REPORT_IEEE.pdf) | Report |
| [docs/presentation](docs/presentation) | Final slides and screenshots |
| [docs/SPEC.md](docs/SPEC.md) | Design specification |
| [docs/RESULTS.md](docs/RESULTS.md) | Test and run results |
| [docs/GUARDRAIL_TESTS.md](docs/GUARDRAIL_TESTS.md) | Guardrails and their tests |
| [docs/RISK_REGISTER.md](docs/RISK_REGISTER.md) | Risks |
| [docs/STANDARDS_MAPPING.md](docs/STANDARDS_MAPPING.md) | OWASP and NIST mapping |
| [docs/DATA_REGISTER.md](docs/DATA_REGISTER.md) | What data is kept, and how long |
| [docs/RUNBOOK.md](docs/RUNBOOK.md) | How to operate it |

Some older documents lag behind the code. If they disagree, the code and tests decide.

## Results

| Check | Result |
|---|---|
| Automated tests | 716 passed, secret scan clean |
| Code-layer attacks | 25 of 25 stopped |
| Replay of 20 development clients | 20 of 20 same as recorded |
| Money spent | 0 USD |

**What ran live:**

- 6 Dec 2026: real AI, but folder mail, fake GitHub and Calendar, and sign-offs by a test script. E01, E02 and D01 reached handoff; V01 correctly stopped at matching.
- 7 to 8 Dec 2026: one case (C-1) with real AI, Gmail, GitHub and Google Calendar. The builder clicked the staff sign-offs by hand.
- Reminders, change requests, overrun alerts, erasure and cleanup are shown by automated tests only.

## Known limits

- Fake data only, and the test sets were written by the authors, so scores are optimistic.
- The 10 sealed clients, 32 AI-layer attacks and human reading tests were not run.
- Mostly the small free model was used, so the "different checker model" rule is not met in practice.
- The Negotiator and Demo Guide agents are built but not connected to the running services.
- An SRS is written for every accepted offer, although the design skips it when there is no gap.
- Approval reminder and escalation timing exists in code and tests, but no running service calls it.
- Logged-out dashboard page loads can push the system into safe mode.
- A client cannot ask for a new one-time code.
- Agent keys are not re-issued automatically after an emergency stop.
- Outbox mail files are not encrypted.
- One agency, one computer, Windows only.

More detail: [docs/REPORT.md](docs/REPORT.md), section 5.

## Troubleshooting

- **`python` is not recognized:** install Python, tick "Add Python to PATH", open a new terminal.
- **A service did not start:** ports 8701, 8702 or 8703 may be in use. Close the other program.
- **"Running scripts is disabled":** use the full commands with `-ExecutionPolicy Bypass`.
- **A setting seems ignored:** `APP_ENV` or `LLM_MODE` set in your PowerShell window overrides `.env`. Open a new window.
- **A commit is blocked by the secret scan:** remove the secret. Keys belong only in `.env`.

## License

See [LICENSE](LICENSE).
