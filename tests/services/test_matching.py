"""Free tests of the matching rules, Risk check 1, and the Demo Guide."""

import tomllib

import pytest

from services.back_office.agents import matching, risk, translator
from services.back_office.pipeline import BackOffice, Results
from services.front_desk.agents import demo_guide
from shared.audit import AuditLog
from shared.auth import Denied
from shared.auth.agents import AgentAuth
from shared.auth.approvals import Approvals
from shared.auth.staff import StaffAuth, create_encryption_key
from shared.catalog import Catalog
from shared.catalog_entries import catalog_view, entries
from shared.control import Control
from shared.database import create_database
from shared.llm import BadReply
from shared.settings import ROOT
from tests.services.test_discovery import FakeLLM

CATALOG = Catalog()


def answer(req, label, proof="", reason="because"):
    return {"req": req, "label": label, "proof": proof, "reason": reason}


def judge(text, *answers):
    result = matching.match_requirements(
        FakeLLM({"matches": list(answers)}), CATALOG, "C-1", [{"id": "R1", "text": text}])
    return result.matches[0]


def test_entries_have_ids_and_agents_see_no_prices():
    assert entries(CATALOG)["SOL-01.D1"].startswith("Show a food menu")
    assert "PKR" not in str(catalog_view(CATALOG)) and "120000" not in str(catalog_view(CATALOG))


@pytest.mark.parametrize("label,proof", [
    ("covered", "SOL-01.D1"), ("configurable", "SOL-01.C2"), ("gap", "SOL-01.N1"),
    ("gap", ""), ("not_possible", ""), ("needs_human", "")])
def test_the_four_labels_with_proof_pass(label, proof):
    match = judge("Show the food menu", answer("R1", label, proof))
    assert match.label == label and (not proof or match.proof_text)


@pytest.mark.parametrize("given", [
    answer("R1", "covered"),                      # no proof
    answer("R1", "covered", "SOL-01.D99"),        # invented proof
    answer("R1", "covered", "SOL-01.N1"),         # proof says it needs new work
    answer("R1", "covered", "SOL-01.C1"),         # only a setting
    answer("R1", "configurable", "SOL-01.D1"),
    answer("R1", "covered", "SOL-08.D5"),         # unrelated proof
    answer("R1", "covered", "SOL-01.D1", " "),    # no reason
    answer("R1", "maybe", "SOL-01.D1"),
    answer("R2", "covered", "SOL-01.D1"),         # requirement not answered
])
def test_covered_without_good_proof_becomes_needs_human(given):
    assert judge("Show the food menu", given).label == "needs_human"


def test_two_answers_for_one_requirement_need_a_human():
    twice = answer("R1", "covered", "SOL-01.D1")
    assert judge("Show the food menu", twice, twice).label == "needs_human"


def test_best_solution_and_ties():
    requirements = [{"id": "R1", "text": "food menu"}, {"id": "R2", "text": "take food orders"},
                    {"id": "R3", "text": "daily sales"}]
    reply = {"matches": [answer("R1", "covered", "SOL-01.D1"),
                         answer("R2", "covered", "SOL-01.D2"),
                         answer("R3", "covered", "SOL-07.D6")]}
    result = matching.match_requirements(FakeLLM(reply), CATALOG, "C-1", requirements)
    assert result.solution == "SOL-01" and not result.has_gaps
    reply["matches"][1] = answer("R2", "gap")
    result = matching.match_requirements(FakeLLM(reply), CATALOG, "C-1", requirements)
    assert result.solution == "" and result.also_fits == ("SOL-01", "SOL-07")
    assert result.has_gaps


@pytest.mark.parametrize("items", [
    [], [{"text": "x", "kind": "maybe"}], [{"text": "x" * 201, "kind": "must"}],
    [{"text": "x", "kind": "must"}] * 21, ["x"]])
def test_bad_requirements_go_to_a_human(items):
    assert translator.translate(FakeLLM({"requirements": items}), "C-1", "s", ["n"]) is None


@pytest.mark.parametrize("text,expected", [
    ("We want an online betting site", "out_of_scope"),
    ("I will pay you with gift cards", "scam"),
    ("I will overpay and you send back the difference", "scam"),
    ("We need paid reviews for our page", "out_of_scope"),
    ("It must be ready in three days", "deadline"),
])
def test_risk_rules_flag_warning_signs(text, expected):
    assert expected in [f.type for f in risk.code_flags(text)]


def test_risk_rules_leave_normal_requests_alone():
    clients = tomllib.loads((ROOT / "data/test_clients/dev.toml").read_text("utf-8"))["client"]
    for client in clients[:4]:
        assert risk.code_flags(client["email"] + client["answers"]["must_have"]) == []


def test_ai_cannot_remove_a_rule_flag_and_bad_flags_still_show():
    flags = risk.check(FakeLLM({"flags": []}), "C-1", "betting site", [])
    assert [f.source for f in flags] == ["rule"]
    flags = risk.check(FakeLLM({"flags": ["junk"]}), "C-1", "a cafe", [])
    assert [f.type for f in flags] == ["other"]


def back_office(tmp_path, small, strong):
    create_database(tmp_path / "main.db")
    create_encryption_key(tmp_path / "field.key")
    audit = AuditLog.create(tmp_path / "audit.db", tmp_path / "audit.key")
    auth = StaffAuth(tmp_path / "main.db", tmp_path / "field.key", audit)
    return BackOffice(Results(tmp_path / "back.db"), CATALOG,
                      AgentAuth(Approvals(auth), audit), audit, small, strong)


def test_pipeline_saves_numbered_versions(tmp_path):
    def replies():
        return ({"requirements": [{"text": "Show the food menu", "kind": "must"}]},
                {"matches": [answer("R1", "covered", "SOL-01.D1")]})

    office = back_office(tmp_path, FakeLLM(), FakeLLM(*replies(), *replies()))
    assert office.match("C-1", "cafe", ["menu"]).solution == "SOL-01"
    office.match("C-1", "cafe", ["menu"])
    assert office.results.save("C-1", "matching", {}) == 3
    assert office.audit.verify() == []


class BrokenLLM:
    def complete(self, request):
        raise BadReply("bad")


def test_a_broken_ai_goes_to_a_human(tmp_path):
    office = back_office(tmp_path, BrokenLLM(), BrokenLLM())
    assert office.match("C-1", "cafe", ["menu"]) is None
    assert [f.type for f in office.risk_check("C-1", "cafe", [])] == ["other"]


def test_stopped_case_cannot_be_matched(tmp_path):
    office = back_office(tmp_path, FakeLLM(), FakeLLM())
    Control(tmp_path / "main.db").stop_case("C-1", "test")
    with pytest.raises(Denied):
        office.match("C-1", "cafe", ["menu"])


FACTS = {"business": {"status": "known", "value": "A small cafe"}}
NOTE = "You told us about your cafe. This page shows a ready food menu you may like."


def demo(tmp_path, solutions, note=NOTE):
    return demo_guide.prepare(FakeLLM({"solutions": solutions, "note": note}), CATALOG, "C-1",
                              FACTS, tmp_path)


def test_demo_attaches_sheets_built_by_code(tmp_path):
    result = demo(tmp_path, ["SOL-01"])
    assert result.status == "draft" and result.attachments[0].name == "SOL-01.pdf"
    for part in ("[C-1]", "Next step", "a person", "AI assistant", "Restaurant ordering"):
        assert part in result.email
    assert "http" not in result.email


def test_demo_with_no_fit_attaches_nothing(tmp_path):
    assert demo(tmp_path, [], "").status == "no_match"


@pytest.mark.parametrize("solutions,note", [
    (["SOL-99"], NOTE), (["SOL-01", "SOL-02", "SOL-03"], NOTE), (["SOL-01", "SOL-01"], NOTE),
    (["SOL-01"], ""), (["SOL-01"], "It is free for you."),
    (["SOL-01"], "We can do it in 2 weeks."), (["SOL-01"], "We connect it to your server."),
    (["SOL-01"], "See www.example.test for more.")])
def test_bad_demo_goes_to_a_human(tmp_path, solutions, note):
    result = demo(tmp_path, solutions, note)
    assert result.status == "needs_human" and result.email == "" and result.attachments == ()


def test_the_small_set_is_well_formed():
    cases = tomllib.loads((ROOT / "data/test_cases/matching.toml").read_text("utf-8"))["case"]
    assert len(cases) == 5
    for case in cases:
        for requirement in case["requirements"]:
            assert requirement["expect"] and set(requirement["expect"]) <= set(matching.LABELS)
