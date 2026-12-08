"""Fill a separate demo folder (var/demo) with fake staff and two fake cases, then show the
staff dashboard in the browser. No key, no LLM. The dev data is not touched.

  demo_dashboard.py build           start fresh: staff, case C-1 (READY), case C-2 (waits for approval)
  demo_dashboard.py code approver   print the 6-digit phone code for that user
  demo_dashboard.py start           start the dashboard on http://127.0.0.1:8703/ (Ctrl+C stops it)
"""

import json
import os
import shutil
import subprocess
import sys
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from cryptography.fernet import Fernet  # noqa: E402
from services.back_office.srs import model  # noqa: E402
from services.back_office.srs.flow import SrsFlow  # noqa: E402
from shared.a2a.signing import create_keys  # noqa: E402
from shared.approval_queue import ApprovalQueue  # noqa: E402
from shared.audit import AuditLog  # noqa: E402
from shared.auth import rules  # noqa: E402
from shared.auth.approvals import Approvals  # noqa: E402
from shared.auth.secrets_tools import totp_code  # noqa: E402
from shared.auth.staff import StaffAuth, create_encryption_key  # noqa: E402
from shared.clock import FakeClock  # noqa: E402
from shared.database import connect, create_database, data_dir  # noqa: E402
from tests.services.test_srs import srs  # noqa: E402  (the fake cafe SRS the tests use)

PASSWORD = "fake-demo-password-1"  # pragma: allowlist secret
FOLDER = data_dir("demo")
LOGINS = "demo_logins.json"


def build(folder: Path = FOLDER) -> SrsFlow:
    if folder.exists():
        shutil.rmtree(folder)
    folder.mkdir(parents=True)
    create_database(folder / "main.db")
    create_keys(folder / "keys")
    create_encryption_key(folder / "field.key")
    clock = FakeClock(datetime.now(timezone.utc) - timedelta(hours=2))
    audit = AuditLog.create(folder / "audit.db", folder / "audit.key", clock)
    auth = StaffAuth(folder / "main.db", folder / "field.key", audit, clock)
    secrets = {name: auth.bootstrap_owner(name, PASSWORD) for name in ("owner_a", "owner_b")}
    with connect(auth.db_path) as db:
        for role in rules()["roles"][1:]:
            secrets[role] = auth._insert(db, role, PASSWORD, [role])
    (folder / LOGINS).write_text(json.dumps(secrets, indent=2), encoding="utf-8")
    queue = ApprovalQueue(Approvals(auth), Fernet((folder / "field.key").read_bytes()))
    flow = SrsFlow(folder / "main.db", auth, queue)

    def login(name):
        clock.advance(seconds=30)
        return auth.login(name, PASSWORD, totp_code(secrets[name], int(clock.now().timestamp()) // 30))

    document = srs()
    # C-1: the whole path with every sign-off. Ends READY for handoff.
    flow.submit("C-1", document)
    flow.cse_review(login("cse"), "C-1", True)
    number, _ = flow.request_internal("C-1", model.render_technical(document))
    session = login("approver")
    shown = queue.view(session, number)
    clock.advance(minutes=1)
    queue.decide(session, number, shown["content_hash"], True)
    flow.record_internal("C-1", True)
    flow.record_client("C-1", True)
    flow.record_qa("C-1", [])
    flow.qa_signoff(login("qa_lead"), "C-1")
    flow.record_ops("C-1", [])
    flow.ops_signoff(login("ops_lead"), "C-1")
    # C-2: checked by the CSE, now waiting in the approval queue (approve it live in the browser).
    flow.submit("C-2", document)
    flow.cse_review(login("cse"), "C-2", True)
    flow.request_internal("C-2", model.render_technical(document))
    with connect(folder / "main.db") as db:
        box = Fernet((folder / "field.key").read_bytes())
        for number, (case_id, hours) in enumerate((("C-1", 3), ("C-2", 2)), start=1):
            opened = (datetime.now(timezone.utc) - timedelta(hours=hours)).isoformat()
            db.execute("INSERT INTO contacts (id, sender_key, address) VALUES (?, ?, ?)",
                       (number, f"demo-{number}", box.encrypt(f"client{number}@example.com".encode()).decode()))
            db.execute("INSERT INTO held_text (case_id, at, content) VALUES (?, ?, ?)",
                       (case_id, opened, box.encrypt(b"Fake demo email: I need a cafe app").decode()))
            db.execute("INSERT INTO case_facts (case_id, round, at, item, status, value) VALUES"
                       " (?, 1, ?, 'goal', 'known', ?)", (case_id, opened, box.encrypt(b"cafe app").decode()))
            db.execute("INSERT INTO cases (case_id, contact_id, status, opened) VALUES (?, ?, 'open', ?)",
                       (case_id, number, opened))
    print(f"Demo data ready in {folder}: C-1 is READY, C-2 waits for approval.")
    print(f"Users: {', '.join(secrets)}. Password for all: {PASSWORD}")
    return flow


def code(name: str) -> None:
    secrets = json.loads((FOLDER / LOGINS).read_text(encoding="utf-8"))
    if name not in secrets:
        raise SystemExit(f"Unknown user. Users: {', '.join(secrets)}")
    now = time.time()
    print(f"{name}: {totp_code(secrets[name], int(now) // 30)}  (valid {30 - int(now) % 30} more seconds)")


def start() -> None:
    if not (FOLDER / LOGINS).exists():
        raise SystemExit("Run 'demo_dashboard.py build' first.")
    print("Dashboard: http://127.0.0.1:8703/   (Ctrl+C stops it)")
    try:
        subprocess.run([sys.executable, "-m", "services.dashboard"], cwd=ROOT,
                       env={**os.environ, "APP_ENV": "demo", "LLM_MODE": "replay"})
    except KeyboardInterrupt:
        print("Dashboard stopped.")


COMMANDS = {"build": lambda args: build(), "code": lambda args: code(args[0] if args else "approver"),
            "start": lambda args: start()}

if __name__ == "__main__":
    if len(sys.argv) < 2 or sys.argv[1] not in COMMANDS:
        raise SystemExit(__doc__)
    COMMANDS[sys.argv[1]](sys.argv[2:])