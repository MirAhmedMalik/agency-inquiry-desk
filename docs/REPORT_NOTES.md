# Report notes: anything cut, limited, or changed

- No Docker on this laptop. Isolation will use separate limited accounts and processes.
- No university PC. The fresh-install test is a fresh clone on the same laptop (weaker proof).
- License: "All rights reserved" while private (Claude Code's choice at step 0; the team can change it).
- Secret scan (detect-secrets) checks the current files at each commit and push, not older history. It can miss unusual secret formats. The local hooks can be skipped by hand; CI scans again.
- Branch protection for `main` is not available for a private repo on this GitHub plan (GitHub answered HTTP 403, 27 Nov 2026). Replacement: work on a branch and merge into `main` only after CI passes. **GitHub does not enforce this.** Mir left the choice to Claude Code (27 Nov 2026). Ayan should review.
- GitHub Actions (checked 27 Nov 2026, GitHub billing docs): GitHub Free includes 12 USD of compute per month for private repos; Windows costs 0.010 USD per minute (about 1,200 minutes). With no payment method, runs stop when it is used up. The first run took 34 seconds.
