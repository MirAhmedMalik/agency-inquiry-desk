"""SRS screens for staff: list, read, and the sign-off buttons. Every permission is
checked inside SrsFlow (auth.require); this file only shows pages and calls the flow.
"""

import json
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
        items = "".join(f'<li><a href="/srs/{escape(c)}">{escape(c)}</a>: {escape(s)}'
                        f" (version {v})</li>" for c, s, v in cases(flow))
        return HTMLResponse(pages.page("SRS cases", (f"<ul>{items}</ul>" if items else
                                                     "<p>No SRS yet.</p>")
                                       + '<p><a href="/">Back</a></p>'))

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
        return HTMLResponse(pages.page(f"SRS {case}", f"<p>State: {escape(state)}</p>"
                                       f"<pre>{escape(text)}</pre>{forms}"
                                       '<p><a href="/srs">Back</a></p>'))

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