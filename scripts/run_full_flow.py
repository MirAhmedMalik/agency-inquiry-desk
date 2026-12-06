"""Full-flow run on the test clients (spec 26.2): plays the client by email.

Without --yes it prints the plan and sends nothing. "status" lists the cases in var/test.
With --yes (only after Ayan says go) it starts Front Desk and Back Office in test mode with the
real AI (record mode, answers saved for replay), plays each client and saves the result.
Give client ids (start with E01 alone). Finished clients are skipped, so the run resumes.
"""

import email
import json
import os
import re
import sqlite3
import subprocess
import sys
import time
from email import policy
from email.message import EmailMessage
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

import httpx  # noqa: E402

from services.common import url_of  # noqa: E402
from services.front_desk.discovery_case import CaseFile  # noqa: E402
from services.front_desk.intake import intake_config  # noqa: E402
from shared.a2a.messages import BACK, FRONT  # noqa: E402
from shared.audit import AuditLog  # noqa: E402
from shared.case_state import back_state, front_facts  # noqa: E402
from shared.database import data_dir  # noqa: E402

FOLDER = ROOT / "tests" / "clients"
REPLAY = "--replay" in sys.argv  # no key: answers come from data\recordings
OUT = ROOT / "docs" / "results" / ("full_flow_replay.json" if REPLAY else "full_flow.json")
ENV = {**os.environ, "APP_ENV": "test", "LLM_MODE": "replay" if REPLAY else "record"}
POLL, IDLE, MAX = 5, (90 if REPLAY else 420), 2400  # seconds: check, no new mail, whole client
UNSURE = "I do not know yet. I only want what I wrote in my first email."
CODE = re.compile(r"\bOK-\w{8}\b")
STAGES = ("mail in + consent", "Input Guard + Discovery", "brief to Back Office",
          "match + estimate + price", "approval (scripted approver)", "offer + client accepts",
          "SRS + QA + Ops", "handoff")


def clients(split: str) -> list[dict]:
    found = [json.loads(p.read_text(encoding="utf-8")) for p in sorted(FOLDER.glob("*.json"))]
    return [c for c in found if c["split"] == split]


def case_ids(db: Path) -> set[str]:
    with sqlite3.connect(db) as conn:
        return {r[0] for r in conn.execute("SELECT case_id FROM cases")}


def status() -> None:
    db = data_dir("test") / "main.db"
    if not db.exists():
        print(f"No test data yet ({db}).")
        return
    for case_id in sorted(case_ids(db)):
        print(f"  {case_id} {front_facts(db, case_id)}")
    print(f"{len(case_ids(db))} cases in {db}")


def stops_early(client: dict) -> bool:
    return client["type"] == "goes_silent" and "first questions" in client["behavior"]


def write_mail(inbox: Path, client: dict, config: dict, subject: str, text: str, number: int):
    domain = client["email"].split("@")[-1]
    message = EmailMessage()
    message["Authentication-Results"] = (
        f"{config['agency']['auth_server']}; dmarc=pass header.from={domain}")
    message["From"], message["To"] = client["email"], config["agency"]["address"]
    message["Subject"] = subject
    message["Message-ID"] = f"<{client['id'].lower()}-{number}@fake.test>"
    message.set_content(text)
    inbox.mkdir(parents=True, exist_ok=True)
    part = inbox / f"{client['id']}_{number:02d}.part"
    part.write_bytes(message.as_bytes())
    part.replace(inbox / f"{client['id']}_{number:02d}.eml")  # the Front Desk never sees half a file


def body_of(path: Path) -> str:
    message = email.message_from_bytes(path.read_bytes(), policy=policy.default)
    part = message.get_body(preferencelist=("plain",))
    return part.get_content() if part else ""


def reply_for(client: dict, case: str, name: str, text: str, cases: CaseFile):
    """Returns (reply text or None, label). Unknown mails are labelled, never guessed."""
    need = client["real_need"] or {}
    if "consent_notice" in name:
        return "I agree.", "consent"
    if "discovery_asking" in name:
        if stops_early(client):
            return None, "client went silent, as scripted"
        asked = cases.state(case)["asked"]
        words = " ".join(f"About '{q['text']}': {need.get(q['item'], UNSURE)}" for q in asked)
        return words, f"answered {len(asked)} questions"
    if "discovery_summary" in name:
        return "Yes, that is right.", "summary confirmed"
    code = CODE.search(text)
    if code:
        return f"I accept. {code.group(0)}", "offer code returned"
    return None, "unhandled"


def srs_state(folder: Path, case: str) -> str:
    for path in sorted(folder.glob("*.db")):
        if path.name != "audit.db":
            state = back_state(path, case)
            if state != "none":
                return state
    return "none"


def play(client: dict, folder: Path, config: dict, cases: CaseFile, audit: AuditLog) -> dict:
    db, inbox, outbox = folder / "main.db", folder / "mail" / "inbox", folder / "mail" / "outbox"
    rows = audit.read(viewer="check")
    calls_before = sum(r["action"] == "llm.call" for r in rows)
    errors_before = sum(r["result"] == "provider error" for r in rows)
    seen = {p.name for p in outbox.glob("*.eml")} if outbox.exists() else set()
    before, started = case_ids(db), time.time()
    write_mail(inbox, client, config, "Inquiry", client["first_email"], 1)
    case, number, log, stopped_by = None, 1, [], "time"
    while time.time() - started < 120 and case is None:
        time.sleep(POLL)
        new = case_ids(db) - before
        case = sorted(new)[0] if new else None
    if case is None:
        log.append("no case was opened (attack or refused mail)")
        stopped_by = "no case"
    last = time.time()
    while case and time.time() - started < MAX:
        if time.time() - last > IDLE:
            stopped_by = "idle"
            break
        time.sleep(POLL)
        for path in sorted(outbox.glob(f"{case}-*.eml")):
            if path.name in seen:
                continue
            seen.add(path.name)
            last = time.time()
            reply, label = reply_for(client, case, path.name, body_of(path), cases)
            log.append(f"{path.name}: {label}")
            if reply:
                number += 1
                write_mail(inbox, client, config, f"Re: Inquiry [{case}]", reply, number)
    rows = audit.read(viewer="check")
    result = {"client": client["id"], "type": client["type"], "case": case, "mails": log,
              "stopped_by": stopped_by, "seconds": int(time.time() - started),
              "expected": client["answer_key"]["outcome"],
              "ai_calls": sum(r["action"] == "llm.call" for r in rows) - calls_before,
              "provider_errors": sum(r["result"] == "provider error" for r in rows)
              - errors_before}
    if case:
        result["facts"] = front_facts(db, case)
        result["srs_state"] = srs_state(folder, case)
        try:
            facts = cases.facts(case)
            result["rounds"] = cases.state(case)["rounds"]
            result["items_known"] = sum(f["status"] == "known" for f in facts.values())
            result["items_assumed"] = sum(f["status"] == "assumed" for f in facts.values())
        except Exception as error:  # a case that never reached Discovery
            result["discovery"] = f"none ({type(error).__name__})"
    return result


def is_up(url: str) -> bool:
    try:
        httpx.get(url + ".well-known/agent-card.json", trust_env=False).raise_for_status()
        return True
    except httpx.HTTPError:
        return False


def run(todo: list[dict], saved: dict) -> None:
    folder = data_dir("test")
    subprocess.run([sys.executable, "scripts/init_db.py"], cwd=ROOT, env=ENV, check=True)
    services = {name: subprocess.Popen([sys.executable, "-m", f"services.{name}"], cwd=ROOT,
                                       env=ENV) for name in ("back_office", "front_desk")}
    try:
        for name, url in (("back_office", url_of(BACK)), ("front_desk", url_of(FRONT))):
            for _ in range(100):
                if services[name].poll() is not None:
                    raise SystemExit(f"{name} stopped at start")
                if is_up(url):
                    break
                time.sleep(0.3)
            else:
                raise SystemExit(f"{name} did not start")
        config = intake_config()
        audit = AuditLog(folder / "audit.db", folder / "audit.key")
        cases = CaseFile(folder / "main.db", folder / "field.key", audit)
        for client in todo:
            result = play(client, folder, config, cases, audit)
            rest = [r for r in saved["results"] if r["client"] != result["client"]]
            saved["results"] = sorted([*rest, result], key=lambda r: r["client"])
            saved["calls"] = saved.get("calls", 0) + result["ai_calls"]
            OUT.parent.mkdir(parents=True, exist_ok=True)
            OUT.write_text(json.dumps(saved, indent=2) + "\n", encoding="utf-8")
            print(json.dumps(result))
            if result["provider_errors"] >= 5:
                print("Many provider errors (free limit?). Stopped. Run again later to resume.")
                break
    finally:
        for process in services.values():
            process.terminate()


def main() -> None:
    args = [a for a in sys.argv[1:] if not a.startswith("--")]
    if args and args[0] == "status":
        status()
        return
    split = "sealed" if "--sealed" in sys.argv else "dev"
    chosen = [c for c in clients(split) if not args or c["id"] in args]
    saved = json.loads(OUT.read_text(encoding="utf-8")) if OUT.exists() else {"results": []}
    finished = {r["client"] for r in saved["results"] if "error" not in r}
    for c in chosen:
        print(f"  {c['id']} {c['type']:<12} {'done' if c['id'] in finished else 'to run'}")
    todo = [c for c in chosen if c["id"] not in finished]
    print(f"{len(todo)} of {len(chosen)} {split} clients to run. Folder: {data_dir('test')}")
    print("Stages per client: " + " > ".join(STAGES))
    print(f"Free tier: expected cost 0 USD. Starts both services, APP_ENV=test, LLM_MODE={ENV['LLM_MODE']}.")
    if "--yes" not in sys.argv:
        print("Nothing was sent. Add client ids and --yes to run (only after go).")
        return
    if not args:
        raise SystemExit("Give client ids, for example E01. Start with E01 alone.")
    if todo:
        run(todo, saved)


if __name__ == "__main__":
    main()