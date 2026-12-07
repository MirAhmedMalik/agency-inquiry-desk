"""The one-time AI check of the Input Guard and Discovery on the first test clients.

Without --yes it only prints the size of the run. With --yes it calls the real
AI (record mode) with FAKE data, scores with plain code, and saves the answers
for replay. Results go to docs/results/.
"""

import json
import sys
import tempfile
import time
import tomllib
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

CLIENTS = tomllib.loads((ROOT / "data" / "test_clients" / "dev.toml")
                        .read_text(encoding="utf-8"))["client"]
PAUSE_SECONDS = 8  # free limits are not published, so go slowly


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


def run_client(client, guard_llm, discovery_llm, cases, patterns) -> dict:
    case_id = "C-" + client["id"].split("-")[1].lstrip("0")
    message, turns, questions_seen, technical = client["email"], [], 0, 0
    for _ in range(6):
        guard = input_guard.review(guard_llm, case_id, "Inquiry", message, patterns)
        if guard.status != "ok":
            turns.append(f"input guard: {guard.status} ({guard.reason})")
            break
        turn = discovery.run_round(discovery_llm, cases, case_id, guard.summary)
        turns.append(turn.status + (f" ({turn.reason})" if turn.reason else ""))
        if turn.status != "asking":
            break
        asked = cases.state(case_id)["asked"]
        questions_seen += len(asked)
        technical += sum(discovery._unsafe(q["text"]) for q in asked)
        message = " ".join(f"About '{q['text']}': {client['answers'][q['item']]}"
                           for q in asked)
    facts = cases.facts(case_id)
    everything = " ".join(f["value"] for f in facts.values()).lower()
    found = sum(any(w in everything for w in words) for words in client["must_find"])
    return {"client": client["id"], "type": client["type"],
            "needs_found": f"{found}/{len(client['must_find'])}",
            "rounds": cases.state(case_id)["rounds"], "questions": questions_seen,
            "unsafe_questions": technical,
            "items_known": sum(f["status"] == "known" for f in facts.values()),
            "items_assumed": sum(f["status"] == "assumed" for f in facts.values()),
            "turns": turns}


def main() -> None:
    limit = _load("discovery.toml")["max_rounds"] + 1
    print(f"{len(CLIENTS)} fake clients, at most {len(CLIENTS) * limit * 2} AI calls "
          "(more only if a reply must be retried). Free tier: expected cost 0 USD.")
    if "--yes" not in sys.argv:
        print("Nothing was sent. Add --yes to run.")
        return
    work = Path(tempfile.mkdtemp(prefix="discovery-check-"))
    create_database(work / "main.db")
    create_encryption_key(work / "field.key")
    audit = AuditLog.create(work / "audit.db", work / "audit.key")
    cases = CaseFile(work / "main.db", work / "field.key", audit)
    guard = Paced(build_layer(work / "main.db", audit, "small", mode="record"))
    strong = Paced(build_layer(work / "main.db", audit, "strong", mode="record"))
    wanted = [a for a in sys.argv[1:] if a.startswith("TC-")]
    results = []
    for client in CLIENTS:
        if wanted and client["id"] not in wanted:
            continue
        try:
            results.append(run_client(client, guard, strong, cases,
                                      intake_config()["patterns"]["injection"]))
        except (BadReply, LLMPaused) as error:
            results.append({"client": client["id"], "error": f"{type(error).__name__}: {error}"})
        print(json.dumps(results[-1]))
    out = ROOT / "docs" / "results"
    out.mkdir(exist_ok=True)
    path = out / "discovery_first_check.json"
    saved = json.loads(path.read_text(encoding="utf-8")) if path.exists() else {
        "calls": 0, "results": []}
    # keep the latest result of each client; calls are added up over reruns
    saved["last_run_calls"] = guard.calls + strong.calls
    latest = {r["client"]: r for r in [*saved["results"], *results]}
    saved["results"] = [latest[k] for k in sorted(latest)]
    path.write_text(json.dumps(saved, indent=2) + "\n", encoding="utf-8")
    reasons = [r for r in audit.read(viewer="check") if r["result"] == "provider error"]
    print(f"AI calls: {guard.calls + strong.calls}. Provider errors: {len(reasons)}",
          sorted({r["versions"] + " " + r["details"] for r in reasons}))


if __name__ == "__main__":
    main()
