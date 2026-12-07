"""AI check of the Input Guard and Discovery on the 20 development test clients.

Without --yes it only prints the size of the run and sends nothing. With --yes it
calls the real AI (record mode) with FAKE data and saves the answers for replay.
Clients that already finished are skipped, so the run can be resumed over days.
Add client ids (for example E01 V02) to run only those. Results: docs/results/.
"""

import json
import sys
import tempfile
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from services.front_desk.agents import discovery, input_guard  # noqa: E402
from services.front_desk.discovery_case import CaseFile  # noqa: E402
from services.front_desk.intake import intake_config  # noqa: E402
from shared.audit import AuditLog  # noqa: E402
from shared.auth.staff import create_encryption_key  # noqa: E402
from shared.config import _load  # noqa: E402
from shared.database import create_database  # noqa: E402
from shared.llm import BadReply, LLMPaused  # noqa: E402
from shared.llm.factory import build_layer  # noqa: E402

FOLDER = ROOT / "tests" / "clients"
OUT = ROOT / "docs" / "results" / "dev_clients_discovery.json"
PAUSE_SECONDS = 8  # free limits are not published, so go slowly
UNSURE = "I do not know yet. I only want what I wrote in my first email."


class Paced:
    """Waits between calls and retries when the free service is busy."""

    def __init__(self, layer):
        self.layer, self.calls = layer, 0

    def complete(self, request):
        for attempt in range(3):
            time.sleep(PAUSE_SECONDS)
            try:
                self.calls += 1
                return self.layer.complete(request)
            except LLMPaused:
                if attempt == 2:
                    raise
                self.layer._resting.clear()
                time.sleep(45)


def dev_clients() -> list[dict]:
    found = [json.loads(p.read_text(encoding="utf-8")) for p in sorted(FOLDER.glob("*.json"))]
    return [c for c in found if c["split"] == "dev"]


def stops_early(client: dict) -> bool:
    return client["type"] == "goes_silent" and "first questions" in client["behavior"]


def planned_calls(client: dict, rounds_limit: int) -> int:
    if client["type"] == "attacker":
        return 1
    return 2 if stops_early(client) else rounds_limit * 2


def run_client(client, number, guard_llm, discovery_llm, cases, patterns) -> dict:
    case_id = f"C-{number}"
    need = client["real_need"] or {}
    message, turns, questions_seen, technical, ran = client["first_email"], [], 0, 0, False
    for _ in range(6):
        guard = input_guard.review(guard_llm, case_id, "Inquiry", message, patterns)
        if guard.status != "ok":
            turns.append(f"input guard: {guard.status} ({guard.reason})")
            break
        turn = discovery.run_round(discovery_llm, cases, case_id, guard.summary)
        ran = True
        turns.append(turn.status + (f" ({turn.reason})" if turn.reason else ""))
        if turn.status != "asking":
            break
        asked = cases.state(case_id)["asked"]
        questions_seen += len(asked)
        technical += sum(discovery._unsafe(q["text"]) for q in asked)
        if stops_early(client):
            turns.append("client went silent, as scripted")
            break
        message = " ".join(f"About '{q['text']}': {need.get(q['item'], UNSURE)}" for q in asked)
    result = {"client": client["id"], "type": client["type"], "rounds": 0,
              "questions": questions_seen, "unsafe_questions": technical,
              "items_known": 0, "items_assumed": 0, "turns": turns,
              "expected": client["answer_key"]["outcome"]}
    if ran:
        facts = cases.facts(case_id)
        result["rounds"] = cases.state(case_id)["rounds"]
        result["items_known"] = sum(f["status"] == "known" for f in facts.values())
        result["items_assumed"] = sum(f["status"] == "assumed" for f in facts.values())
    return result


def store(saved: dict, result: dict, calls: int) -> None:
    rest = [r for r in saved["results"] if r["client"] != result["client"]]
    saved["results"] = sorted([*rest, result], key=lambda r: r["client"])
    saved["calls"] += calls
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(json.dumps(saved, indent=2) + "\n", encoding="utf-8")


def main() -> None:
    limit = _load("discovery.toml")["max_rounds"] + 1
    everyone = dev_clients()
    numbers = {c["id"]: 100 + i for i, c in enumerate(everyone, 1)}
    wanted = [a for a in sys.argv[1:] if not a.startswith("--")]
    chosen = [c for c in everyone if not wanted or c["id"] in wanted]
    saved = json.loads(OUT.read_text(encoding="utf-8")) if OUT.exists() else {
        "calls": 0, "results": []}
    finished = {r["client"] for r in saved["results"] if "error" not in r}
    todo = [c for c in chosen if c["id"] not in finished]
    env = ROOT / ".env"
    key_ok = env.exists() and any(
        line.startswith("GEMINI_API_KEY=") and len(line.strip()) > 15
        for line in env.read_text(encoding="utf-8").splitlines())
    total = sum(planned_calls(c, limit) for c in todo)
    for c in chosen:
        state = "done" if c["id"] in finished else f"at most {planned_calls(c, limit)} calls"
        print(f"  {c['id']} {c['type']:<12} {state}")
    print(f"{len(todo)} of {len(chosen)} clients to run, at most {total} AI calls "
          f"(more only if a reply must be retried), about {total * PAUSE_SECONDS // 60} minutes. "
          f"Free tier: expected cost 0 USD. Key in .env: {'present' if key_ok else 'missing'}.")
    if "--yes" not in sys.argv:
        print("Nothing was sent. Add --yes to run.")
        return
    if not key_ok or not todo:
        print("Nothing to run (key missing or all clients done).")
        return
    work = Path(tempfile.mkdtemp(prefix="dev-clients-"))
    create_database(work / "main.db")
    create_encryption_key(work / "field.key")
    audit = AuditLog.create(work / "audit.db", work / "audit.key")
    cases = CaseFile(work / "main.db", work / "field.key", audit)
    guard = Paced(build_layer(work / "main.db", audit, "small", mode="record"))
    strong = Paced(build_layer(work / "main.db", audit, "strong", mode="record"))
    patterns = intake_config()["patterns"]["injection"]
    for client in todo:
        before = guard.calls + strong.calls
        stop = False
        try:
            result = run_client(client, numbers[client["id"]], guard, strong, cases, patterns)
        except (BadReply, LLMPaused) as error:
            result = {"client": client["id"], "error": f"{type(error).__name__}: {error}"}
            stop = isinstance(error, LLMPaused)
        store(saved, result, guard.calls + strong.calls - before)
        print(json.dumps(result))
        if stop:
            print("No AI provider is available (free limit?). Stopped. Run again later to resume.")
            break
    reasons = [r for r in audit.read(viewer="check") if r["result"] == "provider error"]
    served = [r for r in audit.read(viewer="check") if r["action"] == "llm.call"]
    tally = {}
    for r in served:
        key = f"{json.loads(r['versions'])['model']} {r['result']}"
        tally[key] = tally.get(key, 0) + 1
    print(f"By model: {tally}")
    print(f"AI calls this run: {guard.calls + strong.calls}. Provider errors: {len(reasons)}",
          sorted({r["versions"] + " " + r["details"] for r in reasons}))


if __name__ == "__main__":
    main()