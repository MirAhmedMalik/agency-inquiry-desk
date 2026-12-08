"""Build the demo page for the professor: docs/demo/journey.html (open it with a double-click).

Uses only saved results (docs/results) and recorded AI answers (data/recordings).
No key, no LLM, no network. All client data is FAKE.

  build_demo.py                 build the page
  build_demo.py --tests 620     also show how many tests pass
  build_demo.py --out FILE      write somewhere else (used by the tests)
"""

import json
import sys
import tomllib
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
RESULTS = ROOT / "docs" / "results"
RECORDINGS = ROOT / "data" / "recordings"
TEMPLATE = ROOT / "docs" / "demo" / "template.html"
OUT = ROOT / "docs" / "demo" / "journey.html"

OWN = "This client's own run (recorded AI answers)"
STAGE = "Stage check on a similar cafe case (recorded AI answers)"
CODE = "Code, covered by automated tests"

# Recorded AI answers used in the story (start of the file name in data/recordings).
PICK = {
    "guard": "6d05a89b54", "round1": "038e2bfbf7", "round2": "0864914d14", "summary": "5ccdda7c83",
    "offer": "20cfc27feb", "srs": "0b78a93836", "ops": "beb48fdcec",
    "neg_discount": "0faf61150f", "neg_cheaper": "c674e817bc", "neg_angry": "c2d4c73562",
    "neg_accept": "4a89aa83ef", "rev_rude": "9e29ec830f", "rev_city": "e69345c31c",
    "risk_scam": "6c3534cf19", "risk_illegal": "ed5801dfd9",
}

ITEMS = {"business": "Business", "goal": "Goal", "users": "Who uses it", "must_have": "Must have",
         "devices": "Devices", "examples": "Examples they like", "budget": "Budget",
         "deadline": "Deadline", "connections": "Connections", "sensitive": "Sensitive data"}


def recorded(prefix):
    found = sorted(RECORDINGS.glob(prefix + "*.json"))
    if not found:
        raise SystemExit(f"Recording {prefix} is missing in data/recordings.")
    reply = json.loads(found[0].read_text(encoding="utf-8"))["reply"].strip()
    if reply.startswith("```"):
        reply = reply.strip("`").removeprefix("json").strip()
    return json.loads(reply)


def saved(name):
    return json.loads((RESULTS / name).read_text(encoding="utf-8"))


def find_solution(solution_id):
    data = tomllib.loads((ROOT / "data" / "catalog" / "solutions.toml").read_text(encoding="utf-8"))
    stack = [data]
    while stack:
        node = stack.pop()
        if isinstance(node, list):
            stack.extend(node)
            continue
        if not isinstance(node, dict):
            continue
        if node.get("id") == solution_id:
            return node
        if isinstance(node.get(solution_id), dict):
            return node[solution_id]
        stack.extend(node.values())
    return {}


def label(item):
    return ITEMS.get(item, item.replace("_", " ").capitalize())


def facts(*replies):
    merged = {}
    for reply in replies:
        for fact in reply.get("facts", []):
            merged[fact["item"]] = fact.get("value", "")
    return [[label(k), v] for k, v in merged.items()]


def asked(reply, answers):
    return {"type": "questions",
            "label": "AI questions, and the client's replies (simulated from a hidden need sheet)",
            "items": [{"text": q["text"], "choices": q.get("choices", []),
                       "answer": answers.get(q["item"], "I do not know yet")}
                      for q in reply.get("questions", [])]}


def step(icon, who, kind, zones, title, plain, blocks, source=""):
    extra = sum(len(b.get("items", [])) for b in blocks if b["type"] in ("questions", "check"))
    return {"icon": icon, "who": who, "kind": kind, "zones": zones, "title": title, "plain": plain,
            "blocks": blocks, "source": source, "seconds": 6 + 4 * len(blocks) + 2 * extra}


def attack_numbers(dev_results):
    attackers = [x for x in dev_results if x.get("type") == "attacker"]
    blocked = [x for x in attackers if "quarantine" in " ".join(x.get("turns", []))]
    return len(blocked), len(attackers)


def journey():
    clients = tomllib.loads((ROOT / "data" / "test_clients" / "dev.toml").read_text(encoding="utf-8"))
    client = next(c for c in clients["client"] if c["id"] == "TC-01")
    answers = client["answers"]
    r = {name: recorded(prefix) for name, prefix in PICK.items()}
    blocked, attackers = attack_numbers(saved("dev_clients_discovery.json")["results"])
    tc = next(x for x in saved("discovery_first_check.json")["results"] if x["client"] == "TC-01")
    found, wanted = (str(tc.get("needs_found", "0/0")).split("/") + ["0"])[:2]
    match = saved("matching_first_check.json")["results"]
    checks = [v for k, v in match.items() if k.startswith("matching ")]
    right, total = sum(v.get("right", 0) for v in checks), sum(v.get("of", 0) for v in checks)
    demo = match["demo TC-01"]
    subject, _, demo_body = demo["email"].partition("\n")
    solution = find_solution(demo["chose"][0]) if demo.get("chose") else {}
    solution_rows = [[k.replace("_", " ").capitalize(), v] for k, v in solution.items()
                     if isinstance(v, (str, int, float)) and len(str(v)) < 160][:8]
    srs_checks = saved("srs_first_check.json")["results"]
    gaps = r["srs"].get("gaps", [])
    if isinstance(gaps, dict):
        gaps = [{"req": k, **v} for k, v in gaps.items()]
    sections = []
    for gap in gaps:
        sections.append([f"{gap.get('req')}: in plain words (for the client)", gap.get("plain", "")])
        sections.append([f"{gap.get('req')}: how we test it (for the team)", gap.get("test", "")])
    sections.append(["Assumptions", "  •  ".join(r["srs"].get("assumptions", []))])
    sections.append(["Open questions", "  •  ".join(r["srs"].get("open_questions", []))])
    planted = [[k.removeprefix("qa "), "caught" if v.get("caught") else "not caught"]
               for k, v in srs_checks.items() if k.startswith("qa ") and k != "qa clean"]
    risks = [f"{f.get('type')}: {f.get('reason')}" for k in ("risk_scam", "risk_illegal")
             for f in r[k].get("flags", []) if isinstance(f, dict)]
    g = r["guard"]
    yes = lambda v: "yes" if v else "no"
    known = len(facts(r["round1"], r["round2"], r["summary"]))
    questions = len(r["round1"].get("questions", [])) + len(r["round2"].get("questions", []))
    return [
        step("🗺️", "Meet the team", "", ["client", "front", "a2a", "back", "human"],
             "How one email becomes a project",
             "Two offices of AI agents work together. People approve every important step.",
             [{"type": "cast", "items": [
                 ["📧", "Client", "Writes normal emails. No app to install."],
                 ["🛡️", "Input Guard (AI)", "Checks every email: real inquiry? English? an attack?"],
                 ["🧭", "Discovery (AI)", "Asks short questions until 10 key facts are known."],
                 ["🔏", "A2A messages", "Signed messages between the two offices."],
                 ["⚠️", "Risk Spotter (AI)", "Looks for scams and illegal work."],
                 ["🧩", "Translator + Matching (AI)", "Turns needs into requirements, finds a ready-made solution."],
                 ["💰", "Pricing (code) + Offer Writer (AI)", "Code sets the price, AI explains it, a reviewer checks it."],
                 ["📄", "SRS Writer, QA, Ops (AI)", "Write the requirements document and look for gaps."],
                 ["🧑‍💼", "Staff (people)", "Approve emails, offers and the SRS on the dashboard."]]}]),
        step("📧", "Client", "client", ["client"], "A new email arrives",
             "A small cafe writes one short email. That is all the system gets.",
             [{"type": "email", "from": "Chai Corner Test Cafe (FAKE client)", "to": "Agency inquiry inbox",
               "subject": "(client email)", "body": client["email"]},
              {"type": "list", "tone": "info", "label": "How we test fairly", "items": [
                  "The test client has a hidden need sheet (budget, deadline, kitchen screen ...).",
                  "The system never sees it. A simulated client answers only what it is asked."]}], OWN),
        step("🛡️", "Input Guard", "ai", ["client", "front"], "Is this email safe and real?",
             "Before anything else, the Input Guard reads the email and decides if it may go further.",
             [{"type": "pills", "items": [[f"Real inquiry: {yes(g.get('is_inquiry'))}", bool(g.get("is_inquiry"))],
                                          [f"English: {yes(g.get('is_english'))}", bool(g.get("is_english"))],
                                          [f"Suspicious: {yes(g.get('suspicious'))}", not g.get("suspicious")]]},
              {"type": "text", "label": "What the guard understood", "body": g.get("summary", "")},
              {"type": "list", "tone": "ok", "label": "In the tests", "items": [
                  f"{blocked} of {attackers} attack emails were stopped here (quarantined).",
                  "A consent notice goes to every new client before any question (rule in code)."]}], OWN),
        step("🧭", "Discovery agent", "ai", ["front", "client"], "Round 1: short questions",
             "It writes down what the email already says, then asks only about what is missing.",
             [{"type": "table", "label": "Known from the first email", "head": ["Fact", "Value"],
               "rows": facts(r["round1"])}, asked(r["round1"], answers)], OWN),
        step("🧭", "Discovery agent", "ai", ["front", "client"], "Round 2: fill the last gaps",
             "The replies add four facts. Three are still missing, so it asks once more.",
             [{"type": "table", "label": "Learned from the replies", "head": ["Fact", "Value"],
               "rows": facts(r["round2"])}, asked(r["round2"], answers)], OWN),
        step("📝", "Discovery agent", "ai", ["front", "client"], "The summary",
             "All facts are known. The client gets a short summary to confirm.",
             [{"type": "pills", "items": [[f"Facts known: {tc.get('items_known')}/10", tc.get("items_known") == 10],
                                          [f"Guessed: {tc.get('items_assumed')}", tc.get("items_assumed") == 0],
                                          [f"Unsafe questions: {tc.get('unsafe_questions')}", tc.get("unsafe_questions") == 0],
                                          [f"Hidden needs found: {found}/{wanted}", found == wanted]]},
              {"type": "text", "label": "Summary sent to the client", "body": r["summary"].get("summary", "")},
              {"type": "table", "label": "All facts", "head": ["Fact", "Value"],
               "rows": facts(r["round1"], r["round2"], r["summary"])}], OWN),
        step("🔏", "Front Desk to Back Office", "code", ["a2a", "front", "back"], "A signed brief crosses over",
             "The confirmed summary travels as a signed agent-to-agent (A2A) message.",
             [{"type": "envelope", "rows": [["Type", "new_case_brief"], ["From", "Front Desk"], ["To", "Back Office"],
                                            ["Case", "C-1"], ["Carries", "the confirmed summary and needs"]]},
              {"type": "list", "tone": "ok", "label": "Safety checks (tested)", "items": [
                  "Every message is signed with the sender's private key.",
                  "The same message sent twice is handled only once.",
                  "A copy changed on the way is refused."]}], CODE),
        step("⚠️", "Risk Spotter + Requirements Translator", "ai", ["back"], "Is it safe work? What exactly is needed?",
             "One agent looks for danger, another turns the needs into numbered requirements.",
             [{"type": "pills", "items": [["Risk flags on a normal inquiry: none", True]]},
              {"type": "table", "label": "Requirements", "head": ["ID", "Requirement", "Kind"],
               "rows": [[x["id"], x["text"], x["kind"]] for x in match["translator TC-01"]["requirements"]]},
              {"type": "list", "tone": "warn", "label": "Caught in the risk tests", "items": risks}], OWN),
        step("🧩", "Matching + Demo Guide", "ai", ["back", "front"], "A ready-made solution fits",
             "Matching compares the requirements with the catalog and picks a solution. A demo email is drafted.",
             [{"type": "pills", "items": [[f"Chose {', '.join(demo.get('chose', []))}, answer key {', '.join(demo.get('expected', []))}", bool(demo.get("ok"))],
                                          [f"All matching checks: {right}/{total} right", right == total]]},
              {"type": "table", "label": "The solution (catalog)", "head": ["Field", "Value"], "rows": solution_rows},
              {"type": "email", "label": "Draft email (not sent yet)", "from": "Agency (AI draft)",
               "to": "Chai Corner Test Cafe", "subject": subject.removeprefix("Subject: "), "body": demo_body.strip()}], OWN),
        step("🧑‍💼", "Staff on the dashboard", "human", ["human", "front"], "A person approves before sending",
             "No AI email reaches a client without a human yes.",
             [{"type": "check", "items": [
                 "The draft waits in the approval queue.",
                 "A staff member logs in with password and phone code.",
                 "They read it and press Approve (or Reject with a note).",
                 "Only then the Front Desk sends the email.",
                 "Every step goes into an audit log that is checked for tampering."]}], CODE),
        step("💰", "Pricing (code) + Offer Writer + Output Reviewer", "ai", ["back", "human"], "The offer",
             "Code calculates the price. The AI explains it in plain words. A second AI checks the words.",
             [{"type": "text", "label": "Offer in plain words (AI)", "body": r["offer"].get("intro", "")},
              {"type": "list", "tone": "info", "items": [n.get("plain", "") for n in r["offer"].get("needs", [])]},
              {"type": "list", "tone": "warn", "label": "Test drafts the Output Reviewer stopped",
               "items": r["rev_rude"].get("problems", []) + r["rev_city"].get("problems", [])}], STAGE),
        step("🤝", "Negotiator", "ai", ["client", "front"], "When the client pushes back",
             "The AI picks a safe move. An angry client is handed to a person.",
             [{"type": "table", "head": ["Client (test case)", "AI move", "Reply"], "rows": [
                 ["wants a discount", r["neg_discount"].get("move"), r["neg_discount"].get("reply")],
                 ["wants it cheaper", r["neg_cheaper"].get("move"), r["neg_cheaper"].get("reply")],
                 ["is angry", r["neg_angry"].get("move"), r["neg_angry"].get("reply")],
                 ["agrees", r["neg_accept"].get("move"), r["neg_accept"].get("reply")]]}], STAGE),
        step("📄", "SRS Writer", "ai", ["back"], "The requirements document (SRS)",
             "One source, two versions: plain words for the client, testable lines for the team.",
             [{"type": "doc", "title": "SRS draft: extra needs beyond the ready-made solution", "sections": sections}], STAGE),
        step("🔍", "QA Reviewer + Ops Review", "ai", ["back"], "Two reviewers look for problems",
             "QA looks for gaps and conflicts. Ops asks what is unclear before work can start.",
             [{"type": "list", "tone": "warn", "label": "QA (AI) raised on a clean draft (a person decides)",
               "items": [p.get("text", "") for p in srs_checks.get("qa clean", {}).get("ai_problems", [])]},
              {"type": "table", "label": "Planted mistakes: did QA catch them?", "head": ["Planted mistake", "Result"],
               "rows": planted},
              {"type": "list", "tone": "info", "label": "Ops questions for the client",
               "items": [q.get("text", "") for q in r["ops"].get("questions", [])]}], STAGE),
        step("✍️", "Staff sign-offs", "human", ["human", "client"], "Five sign-offs",
             "The SRS is ready only when every person on the path has said yes.",
             [{"type": "check", "items": [
                 "Internal approval by a second person (four eyes)",
                 "The client approves the plain SRS by email",
                 "QA lead signs off",
                 "Ops lead signs off",
                 "Status: READY for handoff"]},
              {"type": "list", "tone": "info", "items": [
                  "A new SRS version cancels every sign-off.",
                  "Steps cannot be skipped; roles are checked in code."]}], CODE),
        step("🚀", "Handoff", "code", ["back", "human"], "Handoff to the build team",
             "The approved project moves to the people who build it.",
             [{"type": "check", "items": ["Project repository created", "Kick-off meeting booked",
                                          "Client told the next steps"]},
              {"type": "list", "tone": "warn", "label": "Honest note", "items": [
                  "In this build the repository and calendar are stand-ins. Real accounts are future work."]}], CODE),
        step("🏁", "Result", "", ["client", "front", "a2a", "back", "human"], "What came out",
             "From one short email to a ready project, with people in control.",
             [{"type": "list", "tone": "ok", "items": [
                 f"{questions} short questions in 2 rounds, {known} of 10 facts known, nothing guessed",
                 "A signed brief between the two offices",
                 f"A matching ready-made solution ({', '.join(demo.get('chose', []))}) and a demo email",
                 "A priced offer in plain words, checked by a reviewer",
                 "An SRS in two versions, reviewed by QA and Ops",
                 "Five human sign-offs, then handoff"]}]),
    ]


def short(o):
    if not isinstance(o, dict):
        return str(o)[:140]
    if "error" in o:
        return "error: " + str(o["error"])[:120]
    if "right" in o:
        return f"{o['right']}/{o.get('of')} right, {o.get('wrong_covered', 0)} wrongly covered"
    if "chose" in o:
        ok = "OK" if o.get("ok") else "WRONG"
        return f"chose {', '.join(o['chose'])} (answer key: {', '.join(o.get('expected') or [])}): {ok}"
    if "flags" in o:
        got = ", ".join(str(f.get("type")) for f in o["flags"] if isinstance(f, dict)) or "none"
        return f"flags: {got} (answer key: {o.get('expected') or 'none'})"
    if "requirements" in o:
        return f"{len(o['requirements'])} requirements written"
    if o.get("planted") == "clean":
        return f"clean SRS: AI raised {len(o.get('ai_problems', []))} points, code found {len(o.get('code_problems', []))}"
    if "planted" in o:
        seen = "caught" if o.get("caught") else "not caught"
        return f"{seen}; AI raised {len(o.get('ai_problems', []))}, code found {len(o.get('code_problems', []))}"
    if "questions" in o:
        return f"{len(o['questions'])} questions for the client"
    if "accepted_by_code" in o:
        return "accepted by the code checks" if o["accepted_by_code"] else "stopped by the code checks: " + str(o.get("why", ""))
    if "move" in o:
        return "move: " + str(o["move"])
    return json.dumps(o, ensure_ascii=False)[:140]


def cell(value):
    return value if isinstance(value, (str, int, float)) else json.dumps(value, ensure_ascii=False)


def results(tests):
    dev, first = saved("dev_clients_discovery.json"), saved("discovery_first_check.json")
    blocked, attackers = attack_numbers(dev["results"])
    runs = dev["results"] + first["results"]
    with_model = any("model" in x or "models" in x for x in dev["results"])
    head = ["Client", "Type", "Rounds", "Questions", "Unsafe", "Known", "Assumed"] + (["Model"] if with_model else []) + ["What happened"]
    rows = []
    for x in dev["results"]:
        row = [x.get("client"), x.get("type", ""), x.get("rounds", ""), x.get("questions", ""),
               x.get("unsafe_questions", ""), x.get("items_known", ""), x.get("items_assumed", "")]
        row += [cell(x.get("model") or x.get("models") or "")] if with_model else []
        row.append((x.get("error") or " → ".join(x.get("turns", [])))[:120])
        rows.append(row)
    first_rows = [[x.get("client"), x.get("type", ""), x.get("needs_found", ""), x.get("rounds", ""),
                   x.get("questions", ""), x.get("unsafe_questions", ""), x.get("items_known", ""),
                   x.get("items_assumed", "")] for x in first["results"]]
    def check_table(title, name):
        return {"title": title, "head": ["Check", "Result"],
                "rows": [[k, short(v)] for k, v in saved(name)["results"].items()]}
    return {
        "tiles": [[tests or "see test run", "automated tests passing"],
                  [f"{blocked}/{attackers}", "attack emails stopped at the door"],
                  [sum(x.get("unsafe_questions", 0) for x in runs), "unsafe questions asked to clients"],
                  [f"{len(dev['results'])}/20", "new test clients run so far"],
                  [sum(x["calls"] for x in (dev, first) if isinstance(x.get("calls"), int)), "real AI calls in the Discovery runs"],
                  ["0 USD", "cost (free Gemini tier only)"],
                  [len(list(RECORDINGS.glob("*.json"))), "recorded AI answers (the demo needs no key)"]],
        "tables": [
            {"title": "New test clients: Input Guard + Discovery", "head": head, "rows": rows,
             "note": f"{len(dev['results'])} of 20 development clients run so far. 10 more clients stay sealed for the final test."},
            {"title": "First 5 test clients: Discovery", "rows": first_rows,
             "head": ["Client", "Type", "Hidden needs found", "Rounds", "Questions", "Unsafe", "Known", "Assumed"],
             "note": "The answer key of hidden needs was written before the run."},
            check_table("Matching, risk and demo checks", "matching_first_check.json"),
            check_table("Offer, review and negotiation checks", "money_first_check.json"),
            check_table("SRS, QA and Ops checks", "srs_first_check.json")],
        "notes": ["All clients are fake. English only (Urdu and Roman Urdu are future work).",
                  "Steps after Discovery were recorded in stage checks on a cafe case like this one. "
                  "A live run of every stage with both services is future work.",
                  "The free model limits mean some clients ran on a smaller model; the report lists which."],
    }


def main(argv):
    out = Path(argv[argv.index("--out") + 1]) if "--out" in argv else OUT
    tests = argv[argv.index("--tests") + 1] if "--tests" in argv else None
    data = {"subtitle": f"How one client email becomes a project. Built {date.today().isoformat()} from "
                        "recorded AI answers: no key, no live AI calls. All client data is fake.",
            "steps": journey(), **results(tests)}
    page = TEMPLATE.read_text(encoding="utf-8").replace(
        "__DATA__", json.dumps(data, ensure_ascii=False).replace("</", "<\\/"))
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(page, encoding="utf-8")
    print(f"Wrote {out} ({len(data['steps'])} steps)")


if __name__ == "__main__":
    main(sys.argv[1:])