"""Tells the Back Office, once per offer version, that the client approved the offer
with a code. The Front Desk alone knows this; the Back Office then writes the SRS.
"""

from shared.database import connect

SCHEMA = ("CREATE TABLE IF NOT EXISTS accepted (case_id TEXT NOT NULL, version INTEGER NOT NULL,"
          " PRIMARY KEY (case_id, version))")


async def send_accepted(client, db_path, send) -> list[tuple[str, str]]:
    """send(case_id, body) -> "accepted" / "duplicate" / "rejected"."""
    with connect(db_path) as db:
        db.execute(SCHEMA)
        rows = db.execute("SELECT case_id, MAX(version) FROM approvals WHERE item = 'offer'"
                          " AND case_id IS NOT NULL GROUP BY case_id ORDER BY case_id").fetchall()
        sent = {tuple(r) for r in db.execute("SELECT case_id, version FROM accepted")}
    done = []
    for case, version in rows:
        if (case, version) in sent or not client.is_approved(case, "offer"):
            continue
        try:
            result = await send(case, {"offer_version": version})
        except Exception as error:  # Back Office down: tried again next pass
            done.append((case, f"will retry: {type(error).__name__}"))
            continue
        if result in ("accepted", "duplicate"):
            with connect(db_path) as db:
                db.execute("INSERT OR IGNORE INTO accepted VALUES (?, ?)", (case, version))
        done.append((case, f"offer_accepted {result}"))
    return done

PLAIN_SCHEMA = ("CREATE TABLE IF NOT EXISTS plain_srs (case_id TEXT NOT NULL, version INTEGER NOT NULL,"
                " PRIMARY KEY (case_id, version))")
SRS_SCHEMA = ("CREATE TABLE IF NOT EXISTS srs_accepted (case_id TEXT NOT NULL,"
              " version INTEGER NOT NULL, PRIMARY KEY (case_id, version))")


async def send_srs_approved(client, db_path, send) -> list[tuple[str, str]]:
    """Once per SRS version: the client's code for the plain SRS is confirmed."""
    with connect(db_path) as db:
        db.execute(PLAIN_SCHEMA)
        db.execute(SRS_SCHEMA)
        rows = db.execute("SELECT case_id, MAX(version) FROM plain_srs GROUP BY case_id"
                          " ORDER BY case_id").fetchall()
        sent = {tuple(r) for r in db.execute("SELECT case_id, version FROM srs_accepted")}
    done = []
    for case, version in rows:
        if (case, version) in sent or not client.is_approved(case, "srs_plain"):
            continue
        try:
            result = await send(case, {"srs_version": version})
        except Exception as error:  # Back Office down: tried again next pass
            done.append((case, f"will retry: {type(error).__name__}"))
            continue
        if result in ("accepted", "duplicate"):
            with connect(db_path) as db:
                db.execute("INSERT OR IGNORE INTO srs_accepted VALUES (?, ?)", (case, version))
        done.append((case, f"srs_client_approved {result}"))
    return done