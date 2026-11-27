# Step log

## Step 0: Setup

**Plan:** folders, Git, virtual environment with pinned libraries, secret scan with hooks, pytest, setup/run/test scripts, README, license, CI, private GitHub repo, protect `main`.
**Tests:** settings load with no keys; a planted key is caught; fresh clone runs setup and tests.

**Done and tested locally:** setup, 6 free tests, secret scan, run script, fresh clone (setup and tests pass).

**GitHub:** private repo created and pushed; first CI run passed (34 seconds, includes secret scan).

**Step 0 finished.** `main` protection is replaced by the merge-after-CI rule; free CI minutes checked (see REPORT_NOTES).

(Earlier note: protecting `main` is refused (HTTP 403: needs GitHub Pro or a public repo). Waiting for Mir to choose a replacement. Both are now settled.)

## Step 1: Foundation

**Plan (branch `step-1-foundation`):**
- `shared/clock.py` (real and fake clock), `shared/config.py` + `config/*.toml` (caps, models, agency profile).
- `shared/database.py` (main database), `shared/audit.py` (separate database, append-only, keyed chain, end-of-chain checkpoint, personal details hidden).
- `shared/llm/` (one door: cost cap checked before each call, fixed reply form with one retry, cache, fallback, replay).
- `scripts/init_db.py`, `scripts/check_audit.py`; setup runs the first.
- Tests: chain break detected; cap blocks a call; replay works with no provider.

**Built:** everything in the plan. Setup now creates the databases.
**Tested:** 31 free tests pass: chain change, removal and cut-off detected; each cap blocks before the call; replay works and never calls a provider.
**Fixed:** a setup script typo; one wrong number in a test; audit checkpoint made safe for two writers.
**Left for later:** see "Step 1 limits" in REPORT_NOTES.

**Where I stopped:** pull request 1 (`step-1-foundation`) is open. Next: check that CI is green, merge it into `main` (merge-after-CI rule), then start step 2 (read spec 6, 14, 19) on a new branch.
