# Step log

## Step 0: Setup

**Plan:** folders, Git, virtual environment with pinned libraries, secret scan with hooks, pytest, setup/run/test scripts, README, license, CI, private GitHub repo, protect `main`.
**Tests:** settings load with no keys; a planted key is caught; fresh clone runs setup and tests.

**Done and tested locally:** setup, 6 free tests, secret scan, run script, fresh clone (setup and tests pass).

**GitHub:** private repo created and pushed; first CI run passed (34 seconds, includes secret scan).

**Where I stopped:** protecting `main` is refused (HTTP 403: needs GitHub Pro or a public repo). Waiting for Mir to choose a replacement. Still to verify: GitHub Actions free minutes.
