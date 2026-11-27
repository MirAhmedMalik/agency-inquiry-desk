"""Negotiator: the AI only picks a move from a fixed list. Code writes every amount,
and only amounts already in the quote. It cannot give a discount.
"""

import json
from dataclasses import dataclass

from shared import output_checks
from shared.catalog import Catalog
from shared.llm import LLMLayer, LLMRequest
from shared.pricing import Quote, settings, verify

MOVES = {"offer_basic": "basic", "offer_standard": "standard", "offer_phases": "basic",
         "accept": "", "discount_request": "", "human": ""}


@dataclass(frozen=True)
class Answer:
    status: str      # draft, accepted, human
    move: str = ""
    draft: str = ""  # a human must approve it
    reason: str = ""


def respond(llm: LLMLayer, catalog: Catalog, case_id: str, quote: Quote,
            client_summary: str, rounds_so_far: int) -> Answer:
    verify(catalog, quote)  # a wrong price can never be offered
    if rounds_so_far >= settings()["negotiation"]["max_rounds"]:
        return Answer("human", reason="too many rounds of talks")
    needs = {i.req: i.text for i in quote.items}
    # no client name and no prices go to the AI: the same treatment for everyone
    data = json.dumps({"options": {k: [needs[r] for r in o.reqs]
                                   for k, o in quote.options.items()},
                       "client_message": client_summary}, ensure_ascii=False)
    answer = llm.complete(LLMRequest("negotiator", "negotiator", 1, data,
                                     {"move": str, "reply": str}, case_id=case_id,
                                     max_output_tokens=4000))
    move, reply = answer["move"], answer["reply"].strip()
    if move not in MOVES:
        return Answer("human", reason="the AI chose a move that is not allowed")
    if move == "discount_request":
        return Answer("human", move, reason="a discount needs the Owner")
    if move == "human":
        return Answer("human", move, reason="the AI asked for a person")
    if move == "accept":
        # words alone are not approval: that needs the client's one-time code (step 9)
        return Answer("accepted", move)
    found = output_checks.problems([reply])
    if found or not 0 < len(reply) <= 400:
        return Answer("human", move, reason="; ".join(found) or "reply is empty or too long")
    option = quote.options[MOVES[move]]
    price = f"{catalog.price('currency')} {option.price:,}"
    if option.capped:
        price += f", and never more than {catalog.price('currency')} {option.high:,}"
    lines = [reply, "", "This choice includes:", *[f"- {needs[r]}" for r in option.reqs],
             f"Price: {price}."]
    if move == "offer_phases":
        lines.append("We can start with this part and add the rest later.")
    return Answer("draft", move, "\n".join(lines))
