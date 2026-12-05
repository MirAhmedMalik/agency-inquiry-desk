"""SRS screens for staff: list, read, and the sign-off buttons. Every permission is
checked inside SrsFlow (auth.require); this file only shows pages and calls the flow.
"""

import json
import sqlite3
from html import escape

from starlette.responses import HTMLResponse
from starlette.routing import Route

from services.back_office.handoff import srs_from_dict
from services.back_office.srs.model import render_technical
from shared.auth import Denied
from shared.database import connect


def cases(flow) -> list[tuple[str, str, int]]:
    with connect(flow.db_path) as db:
        return db.execute("SELECT case_id, state, version FROM srs_flow"
                          " ORDER BY case_id").fetchall()


def load_srs(flow, case: str):
    with connect(flow.db_path) as db:
        row = db.execute("SELECT * FROM srs_versions WHERE case_id = ?"
                         " ORDER BY version DESC LIMIT 1", (case,)).fetchone()
    if row is None:
        raise ValueError("there is no SRS for this case")
    return srs_from_dict(json.loads(row[3]))


def _cse_ok(flow, token, case, form):
    state = flow.cse_review(token, case, True, form.get("note", ""))
    if state != "internal_approval":
        return f"Moved to: {state}"
    number, _ = flow.request_internal(case, render_technical(load_srs(flow, case)))
    return f"Signed. Sent to the Approver as request {number}."


def _cse_no(flow, token, case, form):
    note = form.get("note", "").strip()
    if not note:
        raise ValueError("say what is wrong")
    return f"Sent back to the writer. State: {flow.cse_review(token, case, False, note)}"


def _qa(flow, token, case, form):
    return f"QA signed. State: {flow.qa_signoff(token, case)}"


def _ops(flow, token, case, form):
    return f"Ops signed. State: {flow.ops_signoff(token, case)}"


def _owner(flow, token, case, form):
    resume = form.get("choice") == "resume"
    note = form.get("note", "").strip()
    if not note:
        raise ValueError("write a reason")
    return f"Owner decided. State: {flow.owner_decide(token, case, resume, note)}"


ACTIONS = {"cse_ok": _cse_ok, "cse_no": _cse_no, "qa": _qa, "ops": _ops, "owner": _owner}

BUTTONS = {
    "cse_review": [("cse_ok", "I reviewed it: send to the Approver", ""),
                   ("cse_no", "Send back", '<input name=note placeholder="what is wrong" required>')],
    "qa": [("qa", "QA sign-off", "")],
    "ops": [("ops", "Ops sign-off", "")],
    "needs_owner": [("owner", "Owner: one more try",
                     '<input type=hidden name=choice value=resume>'
                     '<input name=note placeholder="reason" required>'),
                    ("owner", "Owner: stop",
                     '<input type=hidden name=choice value=stop>'
                     '<input name=note placeholder="reason" required>')],
}


def _rows(db, sql: str, args: tuple = ()) -> list:
    try:
        return db.execute(sql, args).fetchall()
    except sqlite3.OperationalError:  # a table that does not exist yet = nothing to show
        return []


def _table(headers: list[str], rows: list) -> str:
    if not rows:
        return ""
    head = "".join(f"<th>{escape(h)}</th>" for h in headers)
    body = "".join("<tr>" + "".join(f"<td>{escape('' if c is None else str(c))}</td>" for c in r)
                   + "</tr>" for r in rows)
    return f"<table><tr>{head}</tr>{body}</table>"


def extras(flow, case: str) -> str:
    """Read-only facts for staff: rounds used, latest note, sign-offs, questions and answers."""
    status = flow.status(case)
    rounds = ", ".join(f"{k} {status.get(k, 0)}" for k in ("internal", "client", "qa", "ops"))
    chips = "".join(f'<span class="b b-n">{escape(k)} {status.get(k, 0)}</span> ' for k in ("internal", "client", "qa", "ops"))
    out = [f"<p class=chips>Rounds used: {chips}</p>"]
    if status.get("note"):
        out.append(f"<p>Latest note: {escape(status['note'])}</p>")
    with connect(flow.db_path) as db:
        signs = _rows(db, 'SELECT version, kind, "by", at FROM srs_signoffs'
                          " WHERE case_id = ? ORDER BY at", (case,))
        questions = _rows(db, "SELECT q.version, q.to_who, q.text, q.status, a.answer"
                              " FROM srs_questions q LEFT JOIN srs_answers a ON a.question_id = q.id"
                              " WHERE q.case_id = ? ORDER BY q.id", (case,))
        if not questions:
            questions = [tuple(r) + ("",) for r in _rows(
                db, "SELECT version, to_who, text, status FROM srs_questions"
                    " WHERE case_id = ? ORDER BY id", (case,))]
        rejected = _rows(db, "SELECT id FROM approvals WHERE action = 'approve_handoff'"
                             " AND case_id = ? AND status = 'rejected'", (case,))
    if signs:
        from services.dashboard.pages import fold, short_time
        signs = [(v, k, b, short_time(a)) for v, k, b, a in signs]
        out.append(fold(f"Sign-offs ({len(signs)})", _table(["Version", "Kind", "By", "At"], signs)))
    if questions:
        out.append("<h3>Questions</h3>" + _table(["Version", "To", "Question", "Status", "Answer"],
                                                  questions))
    if rejected:
        out.append("<p><b>The handoff was rejected by the Approver. It will not be requested"
                   " again: a human must decide what to do.</b></p>")
    return "".join(out)


def routes(dash, flow) -> list[Route]:
    from services.dashboard import pages
    from services.dashboard.app import csrf_for

    def signed_in(request):
        token = dash._token(request)
        try:
            dash.ctx.auth.require(token, "view_dashboard")
        except Denied:
            return None
        return token

    async def listing(request):
        if signed_in(request) is None:
            return dash._show(request)
        rows = [[f'<a href="/srs/{escape(c)}">{escape(c)}</a>', pages.badge(s), str(v)]
                for c, s, v in cases(flow)]
        body = pages.table(["Case", "State", "Version"], rows) if rows else "<p>No SRS yet.</p>"
        return HTMLResponse(pages.page("SRS cases", body + '<p><a href="/">Back</a></p>'))

    async def show(request):
        token, case = signed_in(request), request.path_params["case"]
        if token is None:
            return dash._show(request)
        try:
            text = render_technical(load_srs(flow, case))
        except ValueError as error:
            return dash._show(request, str(error), 404)
        state = flow.status(case)["state"]
        csrf = csrf_for(token)
        forms = "".join(pages.form(f"/srs/{case}/{name}", csrf, fields, label)
                        for name, label, fields in BUTTONS.get(state, []))
        return HTMLResponse(pages.page(f"SRS {case}", ""
                                       f"{extras(flow, case)}<pre>{escape(text)}</pre>{forms}"
                                       '<p><a href="/srs">Back</a></p>', lead=pages.badge(state)))

    def act(name):
        async def handler(request):
            case = request.path_params["case"]
            try:
                form = await dash._form(request)
                message = ACTIONS[name](flow, dash._token(request), case, form)
            except (Denied, ValueError, KeyError) as error:
                return dash._show(request, f"Not done: {error}",
                                  403 if isinstance(error, Denied) else 400)
            return dash._show(request, message)
        return handler

    return ([Route("/srs", listing), Route("/srs/{case}", show)]
            + [Route(f"/srs/{{case}}/{n}", act(n), methods=["POST"]) for n in ACTIONS])