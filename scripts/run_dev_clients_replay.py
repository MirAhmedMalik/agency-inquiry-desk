"""Replay check: the 20 dev clients again from data/recordings. No key, no AI call, 0 USD.

Compares each result with the recorded run (docs/results/dev_clients_discovery.json).
Writes docs/results/dev_clients_replay.json.
"""

import json
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "scripts"))

import run_dev_clients_check as chk  # noqa: E402
from services.front_desk.discovery_case import CaseFile  # noqa: E402
from services.front_desk.intake import intake_config  # noqa: E402
from shared.audit import AuditLog  # noqa: E402
from shared.auth.staff import create_encryption_key  # noqa: E402
from shared.database import create_database  # noqa: E402
from shared.llm.factory import build_layer  # noqa: E402

OUT = ROOT / "docs" / "results" / "dev_clients_replay.json"
KEYS = ("rounds", "questions", "unsafe_questions", "items_known", "items_assumed", "turns")


def main() -> None:
    everyone = chk.dev_clients()
    numbers = {c["id"]: 100 + i for i, c in enumerate(everyone, 1)}
    wanted = [a for a in sys.argv[1:] if not a.startswith("--")]
    chosen = [c for c in everyone if not wanted or c["id"] in wanted]
    saved = json.loads(chk.OUT.read_text(encoding="utf-8"))
    recorded = {r["client"]: r for r in saved["results"]}
    work = Path(tempfile.mkdtemp(prefix="dev-replay-"))
    create_database(work / "main.db")
    create_encryption_key(work / "field.key")
    audit = AuditLog.create(work / "audit.db", work / "audit.key")
    cases = CaseFile(work / "main.db", work / "field.key", audit)
    guard = build_layer(work / "main.db", audit, "small", mode="replay")
    strong = build_layer(work / "main.db", audit, "strong", mode="replay")
    patterns = intake_config()["patterns"]["injection"]
    results, same, differ, errors = [], 0, [], []
    for client in chosen:
        try:
            result = chk.run_client(client, numbers[client["id"]], guard, strong, cases, patterns)
        except Exception as error:  # a missing recording or a changed request ends up here
            result = {"client": client["id"], "error": f"{type(error).__name__}: {error}"}
        before = recorded.get(client["id"], {})
        if "error" in result:
            errors.append(client["id"])
            print(f"  {client['id']} ERROR  {result['error'][:110]}")
        elif all(result.get(k) == before.get(k) for k in KEYS):
            same += 1
            print(f"  {client['id']} same as recorded run")
        else:
            differ.append(client["id"])
            bad = [k for k in KEYS if result.get(k) != before.get(k)]
            print(f"  {client['id']} DIFFERENT in {bad}")
        results.append(result)
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(json.dumps({"same": same, "different": differ, "errors": errors,
                               "results": results}, indent=2) + "\n", encoding="utf-8")
    print(f"Replay: {same} of {len(chosen)} same, different {differ}, errors {errors}. No AI call was made.")


if __name__ == "__main__":
    main()