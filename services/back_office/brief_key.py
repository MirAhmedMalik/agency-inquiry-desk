"""Which saved answer is the newest: C-1 (brief version 1) or C-1-b<n> (brief version n)."""

from shared.database import connect


def newest_key(office, case: str) -> tuple[str, int]:
    """(results key, brief version) of the newest answered brief. Falls back to (case, 1)."""
    path = getattr(office.results, "db_path", None)
    if path is None:
        return case, 1
    with connect(path) as db:
        has = db.execute("SELECT 1 FROM sqlite_master WHERE type = 'table' AND name = 'results'"
                         ).fetchone()
        rows = db.execute("SELECT DISTINCT case_id FROM results WHERE kind = 'reply' AND"
                          " case_id LIKE ?", (case + "-b%",)).fetchall() if has else []
    best = (1, case)
    for (key,) in rows:
        suffix = key[len(case) + 2:]
        if key.startswith(case + "-b") and suffix.isdigit() and int(suffix) > best[0]:
            best = (int(suffix), key)
    return best[1], best[0]