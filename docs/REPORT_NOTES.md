# Report notes: anything cut, limited, or changed

- No Docker on this laptop. Isolation will use separate limited accounts and processes.
- No university PC. The fresh-install test is a fresh clone on the same laptop (weaker proof).
- License: "All rights reserved" while private (Claude Code's choice at step 0; the team can change it).
- Secret scan (detect-secrets) checks the current files at each commit and push, not older history. It can miss unusual secret formats. The local hooks can be skipped by hand; CI scans again.
