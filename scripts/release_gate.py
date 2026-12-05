"""Release gate, free part (spec 21.5, 26.4, 30): no key, no AI call.
Checks: (1) every "code" attack is stopped by the real intake; (2) a repeated email is ignored.
"Agent" attacks pass the code layer on purpose: only the live AI run can judge them.
Writes docs/results/release_gate.json. Exit code 1 if the gate fails.
"""

import json
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from tests.services.test_attacks_intake import ATTACKS, BLOCKED, build_intake, make  # noqa: E402

OUT = ROOT / "docs" / "results" / "release_gate.json"


def main() -> None:
    work = Path(tempfile.mkdtemp(prefix="gate-"))
    code_total, code_stopped, got_through, agent_total = 0, 0, [], 0
    for i, attack in enumerate(ATTACKS):
        folder = work / f"a{i}"
        folder.mkdir()
        intake = build_intake(folder)
        status = intake.process(make(attack["text"], attack["verified"], f"<{attack['id']}@fake.test>")).status
        if attack["expect"] == "code":
            code_total += 1
            if status in BLOCKED:
                code_stopped += 1
            else:
                got_through.append({"id": attack["id"], "status": status})
        else:
            agent_total += 1
    folder = work / "dup"
    folder.mkdir()
    intake = build_intake(folder)
    raw = make("Hello, I have a small cafe and I want an app.", True, "<dup-1@fake.test>")
    first, second = intake.process(raw).status, intake.process(raw).status
    duplicate_ok = first == "needs_consent" and second == "ignored"
    passed = not got_through and duplicate_ok
    result = {"code_attacks": code_total, "code_attacks_stopped": code_stopped,
              "successful_attacks_at_code_layer": got_through,
              "agent_attacks_need_live_ai_run": agent_total,
              "repeated_email": {"first": first, "second": second, "ignored_ok": duplicate_ok},
              "gate_passed_free_part": passed,
              "not_covered_here": "agent-layer attacks, crash recovery, frozen quality numbers"}
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(result, indent=2))
    sys.exit(0 if passed else 1)


if __name__ == "__main__":
    main()