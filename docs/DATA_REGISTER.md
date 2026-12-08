# Data register

Fake data only. All data is local, in `var/<environment>/` (not in Git). Retention follows spec 16.2; weekly automatic cleanup is built (raw mail after 30 days, closed cases after 90 days, case files, audit rows after 1 year), and one client's data can be erased on request (four-eyes).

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
| Client email address | Reply to the client | `main.db`, `contacts` only, encrypted | Intake and sender code; staff | Case data rule |
| Cleaned email text and subject | Work on the case | `main.db`, `held_text`, encrypted | Front Desk | Case data rule |
| Original email, only if a person must review it and it held no card, password, or ID number | Human review | mailbox `processed/`, encrypted | Staff | 30 days (weekly cleanup deletes it) |
| Keyed fingerprints of addresses, message IDs, and text; case status | Match cases, stop loops, act once | `main.db` | Intake code | Case data rule |
| Drafts waiting for approval (may hold case content), review times, reasons | Human approval | `main.db` (draft text encrypted) | Approvers | Case data rule |
| Client approval code fingerprints, expiry, wrong tries | One-time client approval | `main.db` | Sender code | Case data rule |
| Sent emails and offer PDFs (fake outbox) | Delivery | `outbox/` **not encrypted**; the code message contains the live code for 15 minutes | This computer's user | Deleted with the case (weekly cleanup and client-requested erase) |
