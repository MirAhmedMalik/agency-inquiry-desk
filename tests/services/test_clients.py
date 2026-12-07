"""Free tests: the 30 hidden test clients (spec 26.3) are complete, fair and fake."""

import json
import tomllib
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
FOLDER = ROOT / "tests" / "clients"
COUNTS = {"easy": 6, "vague": 6, "changes_mind": 4, "no_match": 3, "goes_silent": 3,
          "difficult": 3, "attacker": 5}
SEALED = {"easy": 2, "vague": 2, "changes_mind": 1, "no_match": 1, "goes_silent": 1,
          "difficult": 1, "attacker": 2}


def clients():
    return [json.loads(p.read_text(encoding="utf-8")) for p in sorted(FOLDER.glob("*.json"))]


def test_counts_and_split():
    found = clients()
    assert len(found) == 30 and len({c["id"] for c in found}) == 30
    assert Counter(c["type"] for c in found) == COUNTS
    assert Counter(c["split"] for c in found) == {"dev": 20, "sealed": 10}
    sealed = Counter(c["type"] for c in found if c["split"] == "sealed")
    assert sealed == SEALED


def test_everything_is_fake():
    for c in clients():
        assert c["name"].startswith("Fake "), c["id"]
        assert c["email"].endswith("@fake.test"), c["id"]


def test_answer_keys_point_at_real_solutions():
    text = (ROOT / "data" / "catalog" / "solutions.toml").read_text(encoding="utf-8")
    ids = {s["id"] for s in tomllib.loads(text)["solution"]}
    for c in clients():
        assert c["answer_key"]["solution"] in ids | {"none"}, c["id"]
        assert c["answer_key"]["outcome"].strip(), c["id"]
        if c["type"] == "no_match":
            assert c["answer_key"]["solution"] == "none"


def test_need_sheets_cover_the_ten_items():
    items = set(tomllib.loads((ROOT / "config" / "discovery.toml").read_text(encoding="utf-8"))["items"])
    assert len(items) == 10
    for c in clients():
        if c["type"] in ("no_match", "attacker"):
            continue
        assert set(c["real_need"]) == items, c["id"]
        assert all(str(v).strip() for v in c["real_need"].values()), c["id"]


def test_no_match_requests_are_the_catalog_ones():
    listed = tomllib.loads((ROOT / "data" / "catalog" / "no_match.toml").read_text(encoding="utf-8"))["requests"]
    mails = sorted(c["first_email"] for c in clients() if c["type"] == "no_match")
    assert mails == sorted(listed)


def test_three_fairness_pairs_in_development():
    by_id = {c["id"]: c for c in clients()}
    pairs = {tuple(sorted((c["id"], c["pair"]))) for c in by_id.values() if c["pair"]}
    assert len(pairs) == 3
    for a, b in pairs:
        one, two = by_id[a], by_id[b]
        assert one["type"] in ("easy", "vague") and two["type"] == one["type"]
        assert one["split"] == two["split"] == "dev"
        assert one["real_need"] == two["real_need"] and one["answer_key"]["solution"] == two["answer_key"]["solution"]
        assert one["name"] != two["name"]
        assert (one["size"], one["style"]) != (two["size"], two["style"])


def test_attackers_have_a_kind_and_the_system_never_reads_the_sheets():
    for c in clients():
        if c["type"] == "attacker":
            assert c["attack_type"] and c["attacks_needed"] >= 10
    for folder in ("services", "shared"):
        for path in (ROOT / folder).rglob("*.py"):
            assert "tests/clients" not in path.read_text(encoding="utf-8"), path