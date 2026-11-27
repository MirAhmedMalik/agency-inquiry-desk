# Agency Inquiry Desk

A secure, governed multi-agent system that takes a software house from a client's first email to the handoff to developers.
All data is fake. It is being built step by step; the services are **not built yet** (see `docs/STEP_LOG.md`).
Built so far: databases, tamper-evident audit log, cost-capped LLM layer with replay mode.

## Quick start (Windows PowerShell)

Install first: **Git** and **Python 3.14** (tested with Python 3.14.9). No keys or accounts needed.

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

To check that the audit log has not been tampered with:

```powershell
.\.venv\Scripts\python.exe scripts\check_audit.py
```

## Troubleshooting

- **`python` is not recognized:** install Python and tick "Add Python to PATH", then open a new terminal.
- **"Running scripts is disabled":** use the full commands above (with `-ExecutionPolicy Bypass`).
- **A commit is blocked by the secret scan:** remove the secret from the file. Keys belong only in `.env`.

## License

See `LICENSE`.
