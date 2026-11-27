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
