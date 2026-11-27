# Data register

Fake data only. All data is local, in `var/<environment>/` (not in Git). Retention follows spec 16.2; automatic cleanup is **not built yet**.

| Data | Why | Where | Who can see it | How long |
|------|-----|-------|----------------|----------|
| Audit records (case numbers; no personal details intended) | Prove what happened | `audit.db` + checkpoint | Staff and checks (access control comes at step 3) | 1 year |
| Audit chain key | Detect tampering | `audit.key` | This computer's user | Life of the log |
| LLM costs | Enforce cost caps | `main.db` | Staff | Case data rule |
| Saved LLM replies (may hold case content) | Avoid paying twice | `main.db` | Staff | Case data rule |
| Recordings for replay (fake data only) | Run with no key | `data/recordings/` (in Git) | Anyone with the repo | Life of the repo |
