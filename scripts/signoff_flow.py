"""TEST MODE ONLY. Finishes the SRS steps of the case in var/test as scripted staff:
CSE review, Approver (the Front Desk's scripted approver), client approval by mail,
QA Lead and Ops Lead sign-offs. Dry run by default. --yes starts both services
(AI calls are possible in record mode, free tier)."""

import asyncio
import json
import secrets
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
import run_full_flow as rf  # same folder: mail helpers and test settings

from services.back_office.work import build_flow
from services.common import url_of
from services.dashboard.srs_screens import load_srs, render_technical
from services.front_desk.client_approval import ClientApprovals
from services.front_desk.loop import build_front_desk
from shared.auth.approvals import Target
from shared.a2a.messages import BACK, FRONT
from shared.audit import AuditLog
from shared.auth.secrets_tools import totp_code
from shared.database import connect, data_dir
from shared.a2a.envelope import seal
from shared.a2a.signing import load_private
from shared.a2a.transport import deliver
from services.back_office.srs_approval import plain_body

NAMES = {"cse": "scripted_cse", "qa_lead": "scripted_qa", "ops_lead": "scripted_ops"}
MAX, STALL, POLL = 1500, 480, 5


def accounts(folder, auth):
    path = folder / "scripted_signoff.json"
    creds = json.loads(path.read_text(encoding="utf-8")) if path.exists() else {}
    with connect(auth.db_path) as db:
        for role, name in NAMES.items():
            if role not in creds:
                password = secrets.token_urlsafe(24)
                creds[role] = {"password": password,
                               "secret": auth._insert(db, name, password, [role])}
    path.write_text(json.dumps(creds), encoding="utf-8")
    return creds


def login(auth, creds, role):
    step = int(auth.clock.now().timestamp()) // 30
    return auth.login(NAMES[role], creds[role]["password"], totp_code(creds[role]["secret"], step))


def open_code(flow, case):
    with connect(flow.db_path) as db:
        return db.execute("SELECT 1 FROM client_codes WHERE case_id = ? AND item = 'srs_plain'"
                          " AND status = 'open' AND expires > ?",
                          (case, flow.auth.clock.now().isoformat())).fetchone() is not None


def send_plain(flow, folder, case):
    body = plain_body(flow, case)
    if body is None:
        return "not sent: the plain SRS is too long"
    key = load_private(folder / "keys", "back_office")
    wire = seal(key, message_type="srs_plain", sender=BACK, recipient=FRONT,
                case_id=case, clock=None, body=body)
    return asyncio.run(deliver(url_of(FRONT), wire))


def record(folder, case, signed, cid="E01"):
    path = ROOT / "docs" / "results" / "full_flow.json"
    if not path.exists():
        return
    saved = json.loads(path.read_text(encoding="utf-8"))
    for row in saved["results"]:
        if row["client"] == cid:
            row["srs_state"] = rf.srs_state(folder, case)
            row["signoffs_by_script"] = sorted(signed)
    path.write_text(json.dumps(saved, indent=2) + "\n", encoding="utf-8")
    print("full_flow.json updated")


def main():
    if rf.ENV.get("APP_ENV") != "test":
        raise SystemExit("test mode only")
    folder = data_dir("test")
    args = [a for a in sys.argv[1:] if not a.startswith("--")]
    cid = args[0] if args else "E01"
    case = args[1] if len(args) > 1 else sorted(rf.case_ids(folder / "main.db"))[0]
    audit = AuditLog(folder / "audit.db", folder / "audit.key")
    flow = build_flow(folder, audit)
    print(f"Case {case}, state now: {flow.status(case)['state']}")
    print("Plan: CSE review > Approver (scripted) > client code by mail > QA sign-off > Ops sign-off")
    if "--yes" not in sys.argv:
        print("Nothing was started. Add --yes (only after go).")
        return
    creds = accounts(folder, flow.auth)
    client = [c for c in rf.clients("dev") if c["id"] == cid][0]
    config = rf.intake_config()
    inbox, outbox = folder / "mail" / "inbox", folder / "mail" / "outbox"
    used = [int(p.stem.split("_")[1]) for p in (folder / "mail" / "processed").glob(f"{cid}_*.done")]
    seen, number, shown = {p.name for p in outbox.glob("*.eml")}, max(used + [100]), {}
    codes = sorted(outbox.glob(f"{case}-code-*.eml"), key=lambda p: int(p.stem.rsplit("-", 1)[1]))
    if codes:
        seen.discard(codes[-1].name)  # answer the newest open code again, with a new file number
    services = {n: subprocess.Popen([sys.executable, "-m", f"services.{n}"], cwd=ROOT,
                                    env=rf.ENV) for n in ("back_office", "front_desk")}
    try:
        for name, url in (("back_office", url_of(BACK)), ("front_desk", url_of(FRONT))):
            for _ in range(100):
                if services[name].poll() is not None:
                    raise SystemExit(f"{name} stopped at start")
                if rf.is_up(url):
                    break
                time.sleep(0.3)
        started = last_change = time.time()
        state, done = None, set()
        while time.time() - started < MAX and time.time() - last_change < STALL:
            time.sleep(POLL)
            for path in sorted(outbox.glob(f"{case}-*.eml")):
                if path.name in seen:
                    continue
                seen.add(path.name)
                last_change = time.time()
                code = rf.CODE.search(rf.body_of(path))
                if code:
                    number += 1
                    rf.write_mail(inbox, client, config, f"Re: Inquiry [{case}]",
                                  f"I accept. {code.group(0)}", number)
                    print(f"mail {path.name}: code returned")
                else:
                    print(f"mail {path.name}: unhandled (send me this name)")
            now = flow.status(case)["state"]
            if now != state:
                state, last_change = now, time.time()
                print(f"state: {state}")
            try:
                if state == "cse_review" and "cse" not in done:
                    flow.cse_review(login(flow.auth, creds, "cse"), case, True, "scripted review")
                    flow.request_internal(case, render_technical(load_srs(flow, case)))
                    done.add("cse")
                elif state == "client_approval" and "plain" not in done:
                    print(f"plain SRS sent: {send_plain(flow, folder, case)}")
                    done.add("plain")
                elif state == "client_approval" and "code" not in done and not open_code(flow, case):
                    desk = build_front_desk(folder, audit)
                    sender = next(v for v in vars(desk).values() if isinstance(v, ClientApprovals))
                    with connect(flow.db_path) as db:
                        row = db.execute("SELECT content_hash FROM approvals WHERE case_id = ?"
                                         " AND item = 'srs_plain' AND status = 'used'"
                                         " ORDER BY version DESC LIMIT 1", (case,)).fetchone()
                    version = flow.status(case)["version"]
                    sender.send_code(Target("approve_outgoing", case, "srs_plain", version, row[0]))
                    print("fresh SRS code issued")
                    done.add("code")
                elif state == "qa" and "qa" not in done:
                    flow.qa_signoff(login(flow.auth, creds, "qa_lead"), case)
                    done.add("qa")
                elif state == "ops" and "ops" not in done:
                    flow.ops_signoff(login(flow.auth, creds, "ops_lead"), case)
                    done.add("ops")
            except Exception as error:
                text = f"{type(error).__name__}: {error}"[:160]
                if shown.get(state) != text:
                    shown[state] = text
                    print(f"  waiting at {state}: {text}")
        print(f"Stopped. Last state: {state}. Signed: {sorted(done)}")
        if done:
            record(folder, case, done, cid)
    finally:
        for process in services.values():
            process.terminate()


if __name__ == "__main__":
    main()