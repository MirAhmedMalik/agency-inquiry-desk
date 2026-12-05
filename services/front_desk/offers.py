"""Offers. Queue the Owner's price approval and the offer message, then send the
offer once BOTH are approved. Each parked token is used once, then forgotten.
"""

import json
from pathlib import Path

from shared.auth import Denied
from shared.database import connect

SCHEMA = ("CREATE TABLE IF NOT EXISTS offers (case_id TEXT PRIMARY KEY, number INTEGER NOT NULL,"
          " price_number INTEGER NOT NULL, quote_hash TEXT NOT NULL, text TEXT NOT NULL,"
          " files TEXT NOT NULL)")


class OfferStore:
    """The newest offer per case: its text, files and the two approval numbers."""

    def __init__(self, db_path):
        self.db_path = db_path
        with connect(db_path) as db:
            db.execute(SCHEMA)

    def put(self, case: str, *, number: int, price_number: int, quote_hash: str, text: str,
            attachments: tuple) -> None:
        with connect(self.db_path) as db:
            db.execute("INSERT OR REPLACE INTO offers VALUES (?, ?, ?, ?, ?, ?)",
                       (case, number, price_number, quote_hash, text,
                        json.dumps([str(p) for p in attachments])))

    def get(self, case: str) -> dict | None:
        with connect(self.db_path) as db:
            row = db.execute("SELECT number, price_number, quote_hash, text, files FROM offers"
                             " WHERE case_id = ?", (case,)).fetchone()
        if row is None:
            return None
        return {"number": row[0], "price_number": row[1], "quote_hash": row[2], "text": row[3],
                "attachments": tuple(Path(p) for p in json.loads(row[4]))}


def act_on_offers(client, queue, store: OfferStore) -> list[tuple[int, str]]:
    """Returns (request, result): "offer sent", "refused: why" or "stale ... dropped"."""
    ready = queue.ready()
    prices = {t.case_id: (n, t, k) for n, t, k in ready
              if t.action == "approve_price" and t.item == "price"}
    done = []
    for number, target, token in ready:
        if target.action != "approve_outgoing" or target.item != "offer":
            continue
        offer = store.get(target.case_id)
        if offer is None or offer["number"] != number:
            queue.clear(number)
            done.append((number, "stale offer dropped"))
            continue
        price = prices.get(target.case_id)
        if price is None:
            continue  # the Owner has not approved the price yet
        if price[0] != offer["price_number"]:
            queue.clear(price[0])  # an older price: never used for this offer
            continue
        try:
            client.send_offer(price[2], price[1], token, target, offer["text"],
                              offer["attachments"])
            result = "offer sent"
        except (Denied, ValueError) as problem:
            result = f"refused: {problem}"
            queue.audit.append("sender", "ready_action", "refused", case_id=target.case_id,
                               details={"request": number, "reason": str(problem)[:120]})
        queue.clear(number)
        queue.clear(price[0])
        done.append((number, result))
    return done