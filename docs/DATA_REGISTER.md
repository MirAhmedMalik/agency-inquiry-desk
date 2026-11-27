# Data register

Fake data only. All data is local, in `var/<environment>/` (not in Git). Retention follows spec 16.2; automatic cleanup is **not built yet**.

| Data | Why | Where | Who can see it | How long |
|------|-----|-------|----------------|----------|
| Audit records (case numbers; no personal details intended) | Prove what happened | `audit.db` + checkpoint | Staff and checks (access control comes at step 3) | 1 year |
| Audit chain key | Detect tampering | `audit.key` | This computer's user | Life of the log |
| LLM costs | Enforce cost caps | `main.db` | Staff | Case data rule |
| Saved LLM replies (may hold case content) | Avoid paying twice | `main.db` | Staff | Case data rule |
| Recordings for replay (fake data only) | Run with no key | `data/recordings/` (in Git) | Anyone with the repo | Life of the repo |
| Messages between the two services (cleaned content) and their IDs | Process once only; keep a queue | `front_desk.db`, `back_office.db` | The receiving service; staff | Case data rule |
| Message signing keys | Prove who sent a message | `keys/` | This computer's user | Until changed |
| Staff accounts: user name, hashed password, encrypted phone-app secret, roles | Login and permissions | `main.db` (encryption key in `field.key`) | Login code | While the person is staff (removal of accounts is not built; access can be removed) |
| Session, agent key, and approval token fingerprints | Check access | `main.db` | Access code | Until expired or replaced (cleanup not built) |
