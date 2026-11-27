"""Discovery agent: finds out what the client really needs. No tools.

The AI proposes facts and questions. Code decides what is accepted, how many
rounds are allowed, and when to stop or call a human.
"""

import json
import re
from dataclasses import dataclass

from services.front_desk.discovery_case import CaseFile
from shared import plain_words
from shared.config import _load
from shared.llm import LLMLayer, LLMRequest

FORM = {"facts": list, "questions": list, "summary": str}


@dataclass(frozen=True)
class Turn:
    status: str      # asking, summary, needs_human
    email: str = ""  # a DRAFT: a human must approve it before it is sent
    reason: str = ""


def _text(value, limit: int) -> bool:
    return isinstance(value, str) and 0 < len(value.strip()) <= limit and "\n" not in value


def _unsafe(text: str) -> bool:
    """Technical words, links, or promises of price or date."""
    rules = _load("plain_words.toml")
    used = set(re.findall(r"[a-z]+", text.lower())) & set(rules["banned"])
    return bool(used or re.search(r"(?i)https?://|www\.|\bwe (will|can) (deliver|finish)\b"
                                  r"|\bguarantee", text))


def _check_fact(fact, items) -> bool:
    return (isinstance(fact, dict) and set(fact) == {"item", "status", "value", "contradicts"}
            and fact["item"] in items and fact["status"] in ("known", "assumed")
            and _text(fact["value"], 400) and type(fact["contradicts"]) is bool)


def _check_question(question, items) -> bool:
    if not (isinstance(question, dict)
            and set(question) == {"item", "text", "choices", "example"}
            and question["item"] in items and _text(question["text"], 200)
            and _text(question["example"], 150)):
        return False
    choices = question["choices"]
    if not (isinstance(choices, list) and 2 <= len(choices) <= 4
            and all(_text(c, 80) for c in choices)):
        return False
    everything = " ".join([question["text"], question["example"], *choices])
    longest = _load("plain_words.toml")["max_words_per_sentence"]
    return (not _unsafe(everything)
            and all(len(s.split()) <= longest for s in re.split(r"[.?!]", question["text"])))


def run_round(llm: LLMLayer, cases: CaseFile, case_id: str, new_from_client: str,
              held_up_to: int = 0) -> Turn:
    """One client message in, one draft (or a call for a human) out."""
    rules, state = cases.rules, cases.state(case_id)
    if state["status"] in ("confirmed", "needs_human"):
        return Turn("needs_human", reason=f"discovery is already {state['status']}")
    facts = cases.facts(case_id)
    to_check = [i for i in rules["always_ask"] if i not in state["asked_ever"]]
    data = json.dumps({"items": rules["items"], "case_file": facts,
                       "check_by_asking": to_check,
                       "asked_last_time": state["asked"],
                       "new_from_client": new_from_client}, ensure_ascii=False)
    answer = llm.complete(LLMRequest("discovery", "discovery", 2, data, FORM, case_id=case_id,
                                     max_output_tokens=8000))
    state["last_held"] = max(state["last_held"], held_up_to)

    def human(reason: str, new_facts=()) -> Turn:
        state["status"] = "needs_human"
        cases.save(case_id, state, new_facts)
        return Turn("needs_human", reason=reason)

    if not all(_check_fact(f, rules["items"]) for f in answer["facts"]):
        return human("the AI sent a badly formed fact")

    new_facts, conflicts = [], []
    for fact in answer["facts"]:
        old = facts[fact["item"]]
        # a changed "known" answer is never replaced silently, whatever the AI says,
        # unless we had just asked about that item again
        asked = {q["item"] for q in state["asked"]}
        changed = old["status"] == "known" and fact["value"].strip() != old["value"]
        if fact["item"] not in asked and changed and (
                fact["contradicts"] or fact["status"] == "known"):
            conflicts.append(fact["item"])
            new_facts.append((fact["item"], "conflict", fact["value"].strip()))
        elif not (old["status"] == "known" and fact["status"] == "assumed"):
            new_facts.append((fact["item"], fact["status"], fact["value"].strip()))
            facts[fact["item"]] = {"status": fact["status"], "value": fact["value"].strip()}

    summary = answer["summary"].strip()[:800]
    state["summary"] = "" if _unsafe(summary) else summary
    open_items = [i for i, f in facts.items() if f["status"] == "unknown"]

    unchecked = [i for i in to_check if i not in {q["item"] for q in state["asked"]}]
    if (not open_items and not conflicts and not unchecked) or state["rounds"] >= cases.round_limit(state):
        missing = [i for i in rules["important"] if facts[i]["status"] == "unknown"]
        if missing or conflicts:
            return human("still unclear after the last round: "
                         + ", ".join(missing + conflicts), new_facts)
        state["status"], state["asked"] = "summary", []
        cases.save(case_id, state, new_facts)
        return Turn("summary", cases.summary_email(case_id))

    wanted = set(open_items) | set(conflicts) | set(unchecked)
    questions, seen = [], set()
    for question in answer["questions"]:
        if _check_question(question, rules["items"]) and question["item"] in wanted - seen:
            questions.append(question)
            seen.add(question["item"])
    questions = questions[:rules["max_questions"]]
    if len(questions) < min(rules["min_questions"], len(wanted)) or not set(conflicts) <= seen:
        return human("the AI did not give enough usable, plain questions", new_facts)

    state["rounds"] += 1
    state["status"] = "asking"
    state["asked"] = [{"item": q["item"], "text": q["text"]} for q in questions]
    state["asked_ever"] = sorted(set(state["asked_ever"]) | seen)
    cases.save(case_id, state, new_facts)
    return Turn("asking", cases.questions_email(case_id, questions))
