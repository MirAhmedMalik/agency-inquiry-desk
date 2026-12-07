# Agency Inquiry Desk

A secure, governed multi-agent system that takes a software house from a client's first email to the handoff to developers.
All data is fake. The agents are built and tested with stand-ins and recorded answers (see `docs/REPORT.md`, `docs/RUNBOOK.md`, `docs/RISK_REGISTER.md`).
Built so far: databases, tamper-evident audit log, cost-capped LLM layer with replay mode, two services exchanging signed A2A messages,
staff logins and roles, approval tokens, and the emergency stop and a local control panel (see below).
The run command starts both services on this computer (ports 8701 and 8702), sends fake messages, and stops them.

## Quick start (Windows PowerShell)

Install first: **Git** and **Python 3.13 or 3.14** (tested with Python 3.13.5 and 3.14.9; a fresh clone was set up, run and tested on 3.13.5 on 6 Dec 2026 with 622 tests passing). No keys or accounts needed.

```powershell
powershell -ExecutionPolicy Bypass -File scripts\setup.ps1
```

```powershell
powershell -ExecutionPolicy Bypass -File scripts\run.ps1
```

```powershell
powershell -ExecutionPolicy Bypass -File scripts\test.ps1
```

Tested on Windows 10 only. Mac and Linux are not tested.

Optional live mode (free Google Gemini key, **fake data only**): put the key after `GEMINI_API_KEY=` in `.env`. `scripts\run_discovery_check.py` shows the size of the AI check; add `--yes` to run it.

To open the control panel (this computer only; needs a staff account made in the seed step):

```powershell
.\.venv\Scripts\python.exe -m services.dashboard
```

Then open http://127.0.0.1:8703/ in a browser.

To check that the audit log has not been tampered with:

```powershell
.\.venv\Scripts\python.exe scripts\check_audit.py
```

The setup also checks the sample catalog and builds the solution sheet PDFs in `var\dev\sheets`.

To delete the local dev data and start fresh (it asks you to confirm):

```powershell
.\.venv\Scripts\python.exe scripts\reset.py
```

## What the running system does

`scripts\run.ps1` starts the Front Desk and the Back Office services. The Front Desk reads client emails from `var\<env>\mail\inbox` (files, no real
Gmail yet) and writes its replies to `var\<env>\mail\outbox`. Nothing is sent to a client without a human approval in the control panel.
In the control panel: the home page shows Alerts (anything that needs a human) and the approval queue; `/srs` lists SRS cases; `/scope` shows
client change requests. Only when `APP_ENV` is `test`, a scripted approver approves items automatically; it does not exist in live mode.
The whole flow has been tested with stand-ins and recordings. A live run of both services with a real AI is planned (see `docs/CURRENT_STATE.md`).

## Troubleshooting

- **`python` is not recognized:** install Python and tick "Add Python to PATH", then open a new terminal.
- **A service did not start:** another program may be using port 8701 or 8702. Close it and run again.
- **"Running scripts is disabled":** use the full commands above (with `-ExecutionPolicy Bypass`).
- **A commit is blocked by the secret scan:** remove the secret from the file. Keys belong only in `.env`.

## License

See `LICENSE`.
