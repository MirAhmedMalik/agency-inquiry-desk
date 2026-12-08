"""Free tests: prices match the price list and bad prices are blocked."""

import re
from dataclasses import replace
from datetime import datetime, timezone

import pytest
from pypdf import PdfReader

from services.back_office.agents import budget, estimator
from services.front_desk.agents import negotiator, output_reviewer, proposal_writer
from shared import output_checks, plain_words, pricing, proposal_pdf
from shared.auth import rules
from shared.catalog import Catalog
from shared.config import _load, app_config
from shared.llm import LLMPaused
from shared.pricing import BadPrice, Item, build_quote
from shared.settings import ROOT
from tests.services.test_discovery import FakeLLM

CATALOG = Catalog()
NOW = datetime(2026, 11, 27, tzinfo=timezone.utc)


def items(gap_text="Give reward points to repeat restaurant guests"):
    return estimator.estimate(CATALOG, [
        Item("R1", "Show the food menu", "must", "covered", "SOL-01.D1"),
        Item("R2", "Show our logo and colors", "nice", "configurable", "SOL-01.C1"),
        Item("R3", gap_text, "nice", "gap"),
    ])


QUOTE = build_quote(CATALOG, items())


def test_prices_match_the_price_list():
    basic, standard, complete = (QUOTE.options[k] for k in ("basic", "standard", "complete"))
    assert basic.price == 120000                      # SOL-01 on the price list
    assert standard.price == 120000 + 8000            # plus logo and colors
    names = [line.name for line in complete.lines]
    assert names[-3:] == ["New work", "Oversight", "Risk buffer"]
    gap = QUOTE.items[2]
    work = pricing.expected(gap.hours) * 3500
    new_work, oversight, buffer = complete.lines[-3:]
    assert new_work.price == round(work / 100) * 100
    assert oversight.price == round(work * 0.12 / 100) * 100
    assert buffer.price == round(work * 0.15 / 100) * 100
    assert complete.price == sum(line.price for line in complete.lines)
    assert complete.low < complete.price < complete.high and not complete.capped


def test_estimate_shows_evidence():
    gap = QUOTE.items[2]
    assert gap.confidence in ("high", "medium") and "PP-01" in gap.evidence[0]
    assert "40 hours" in gap.evidence[0]


def test_no_similar_project_means_low_confidence_wider_range_and_a_cap():
    unknown = items("Control water pumps from soil sensors")
    gap = unknown[2]
    assert gap.confidence == "low" and gap.hours[2] / gap.hours[0] > 3
    assert build_quote(CATALOG, unknown).options["complete"].capped
    assert any("low confidence" in r.reason for r in estimator.review(CATALOG, unknown))


@pytest.mark.parametrize("change", [
    {"price": 1}, {"price": QUOTE.options["complete"].price - 5000}, {"high": 10**9},
    {"capped": True}, {"lines": QUOTE.options["complete"].lines[:-1]}])
def test_bad_prices_are_blocked(change):
    options = {**QUOTE.options,
               "complete": replace(QUOTE.options["complete"], **change)}
    bad = replace(QUOTE, options=options)
    with pytest.raises(BadPrice):
        pricing.verify(CATALOG, bad)
    with pytest.raises(BadPrice):
        proposal_pdf.content(CATALOG, bad, None, NOW)
    with pytest.raises(BadPrice):
        negotiator.respond(FakeLLM(), CATALOG, "C-1", bad, "cheaper", 0)


@pytest.mark.parametrize("item", [
    Item("R1", "x", "must", "needs_human"),
    Item("R1", "x", "must", "gap"),                                   # no hours
    Item("R1", "x", "must", "gap", hours=(5, 4, 3), confidence="high"),
    Item("R1", "x", "nice", "covered", "SOL-01.D1"),                  # no must-have
])
def test_unclear_or_impossible_input_is_not_priced(item):
    with pytest.raises(BadPrice):
        build_quote(CATALOG, [item])


def test_hours_far_from_the_evidence_are_blocked():
    changed = items()
    changed[2] = replace(changed[2], hours=(400, 500, 600))
    assert any(r.level == "block" for r in estimator.review(CATALOG, changed))


def test_leave_one_out_error_is_measured():
    error = estimator.leave_one_out(CATALOG)
    print(f"leave-one-out average error: {error:.0f}%")
    assert 0 < error < 100


@pytest.mark.parametrize("text,amount", [
    ("About 150,000 rupees.", 150000), ("1.5 lakh", 150000), ("20k only", 20000),
    ("100,000. Actually up to 160,000.", 160000), ("Not sure", None), ("$500", None)])
def test_budget_is_read(text, amount):
    assert budget.read_budget(text) == amount


def test_risk_check_two_flags_a_small_budget():
    assert [f.type for f in budget.check_budget("20,000", QUOTE)] == ["budget"]
    assert budget.check_budget("500,000", QUOTE) == []


@pytest.mark.parametrize("bad", [
    "Pay PKR 5 now.", "It costs 90000.", "We guarantee success.", "Hurry, today only.",
    "Our margin is small.", "Other clients pay more.", "See www.example.test.",
    "We connect your server.", f"{output_checks.CANARY}"])
def test_output_code_checks_block(bad):
    assert output_checks.problems([bad])


def plain_answer(**changes):
    answer = {"intro": "This helps your guests order food from you.",
              "needs": [{"req": f"R{n}", "plain": "You get this for your cafe."}
                        for n in (1, 2, 3)]}
    return {**answer, **changes}


def write(answer):
    return proposal_writer.write(FakeLLM(answer), "C-1", "cafe", QUOTE)


def test_proposal_words_must_cover_exactly_the_offer():
    assert write(plain_answer())[0]
    for bad in (plain_answer(needs=plain_answer()["needs"][:2]),
                plain_answer(needs=[*plain_answer()["needs"],
                                    {"req": "R9", "plain": "A free extra."}]),
                plain_answer(intro="It is only PKR 100."), plain_answer(intro="")):
        assert write(bad)[0] is None


def test_proposal_pdf_has_every_required_part_and_only_quote_amounts(tmp_path):
    words, _ = write(plain_answer())
    sections = proposal_pdf.content(CATALOG, QUOTE, words, NOW)
    text = " ".join(p.extract_text() for p in
                    PdfReader(proposal_pdf.build(sections, tmp_path / "offer.pdf")).pages)
    for part in ("Basic", "Standard", "Complete", "What we assume", "not included",
                 "What we need from you", "Help after delivery", "changes",
                 "good until 11 December 2026", "not final", "AI assistant"):
        assert part in text, part
    amounts = {int(a.replace(",", "")) for a in re.findall(r"PKR\s+([\d,]+\d)", text)}
    assert amounts and amounts <= QUOTE.amounts()
    assert "margin" not in text.lower() and "hourly" not in text.lower()


def test_template_words_are_plain():
    template = _load("proposal.toml")
    lines = [v for value in template.values() if isinstance(value, (list, str))
             for v in (value if isinstance(value, list) else [value])]
    lines = [line if line.endswith(".") else line + "." for line in lines]
    assert not [p for p in plain_words.problems(lines)
                if "technical" in p or "too long" in p]


def test_reviewer_uses_a_different_model_than_the_writer():
    models = app_config()["llm"]["models"]
    assert not set(models["writer"]) & set(models["reviewer"])


class Down:
    def complete(self, request):
        raise LLMPaused("down")


def test_reviewer_fails_safe():
    texts = ["You get a food menu."]
    assert output_reviewer.review(FakeLLM({"passed": True, "problems": []}), "C-1", [], texts).passed
    for llm in (Down(), FakeLLM({"passed": False, "problems": []}),
                FakeLLM({"passed": True, "problems": ["an invented feature"]})):
        assert not output_reviewer.review(llm, "C-1", [], texts).passed
    # code failures never reach the AI
    assert not output_reviewer.review(FakeLLM(), "C-1", [], ["We guarantee it."]).passed


def negotiate(move, reply="We can start small with you.", rounds=0):
    llm = FakeLLM({"move": move, "reply": reply})
    answer = negotiator.respond(llm, CATALOG, "C-1", QUOTE, "too costly", rounds)
    return answer, llm


def test_negotiator_offers_only_listed_prices():
    answer, llm = negotiate("offer_basic")
    assert answer.status == "draft" and "PKR 120,000" in answer.draft
    assert "120000" not in llm.requests[0].client_text


@pytest.mark.parametrize("move,reply", [
    ("discount_request", "Sure."), ("give_discount", "Sure."), ("human", "x"),
    ("offer_basic", "We can do it for PKR 50000."), ("offer_basic", "Hurry, last chance."),
    ("offer_basic", "")])
def test_negotiator_cannot_discount_or_invent(move, reply):
    assert negotiate(move, reply)[0].status == "human"


def test_negotiation_stops_after_three_rounds():
    assert negotiate("offer_basic", rounds=3)[0].status == "human"


def test_price_approval_belongs_to_the_owner_with_four_eyes():
    rule = rules()["actions"]["approve_price"]
    assert rule["roles"] == ["owner"] and rule["four_eyes"]
    assert (ROOT / "config" / "estimate.toml").exists()


def test_tiers_differ_even_when_every_need_is_a_must_have():
    musts = estimator.estimate(CATALOG, [
        Item("R1", "Show the food menu", "must", "covered", "SOL-01.D1"),
        Item("R2", "Show our logo and colors", "must", "configurable", "SOL-01.C1"),
        Item("R3", "Give reward points to repeat restaurant guests", "must", "gap"),
    ])
    quote = build_quote(CATALOG, musts)
    basic, standard, complete = (quote.options[k] for k in ("basic", "standard", "complete"))
    assert basic.price == 120000 + 8000
    assert not any(line.name == "New work" for line in basic.lines)
    assert standard.price == complete.price > basic.price
    assert any(line.name == "New work" for line in standard.lines)
    pricing.verify(CATALOG, quote)


def test_when_every_must_have_is_new_work_basic_still_holds_it():
    gaps = estimator.estimate(CATALOG, [
        Item("R1", "Give reward points to repeat restaurant guests", "must", "gap"),
        Item("R2", "Show our logo and colors", "nice", "configurable", "SOL-01.C1"),
    ])
    quote = build_quote(CATALOG, gaps)
    assert quote.options["basic"].reqs == ("R1",)
    assert any(line.name == "New work" for line in quote.options["basic"].lines)
    pricing.verify(CATALOG, quote)
