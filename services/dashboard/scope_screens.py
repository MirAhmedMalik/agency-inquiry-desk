"""Scope screens: a human decides each request (included, goodwill, change order, declined).
The permission and the recorded reason are checked inside ScopeDesk.decide.
"""

from html import escape

from starlette.responses import HTMLResponse
from starlette.routing import Route

from shared.auth import Denied
from shared.database import connect

CHOICES = ("included", "goodwill", "change_order", "declined")


def waiting(desk) -> list[tuple]:
    with connect(desk.db_path) as db:
        return db.execute("SELECT id, case_id, request, suggestion, req, reason FROM"
                          " scope_decisions WHERE status = 'waiting' ORDER BY id").fetchall()


def routes(dash, desk) -> list[Route]:
    from services.dashboard import pages
    from services.dashboard.app import csrf_for

    async def listing(request):
        token = dash._token(request)
        try:
            dash.ctx.auth.require(token, "view_dashboard")
        except Denied:
            return dash._show(request)
        csrf = csrf_for(token)
        options = "".join(f"<option>{c}</option>" for c in CHOICES)
        items = ""
        for number, case, text, suggestion, req, reason in waiting(desk):
            fields = (f"<select name=choice>{options}</select>"
                      '<input name=why placeholder="reason (needed for goodwill or declined)">')
            items += (f"<h3>Request {number} - case {escape(case)}</h3><p>{escape(text)}</p>"
                      f"<p>Suggestion: {escape(suggestion)} {escape(req)} {escape(reason)}</p>"
                      + pages.form(f"/scope/{number}/decide", csrf, fields, "Decide"))
        body = (items or "<p>Nothing waiting.</p>") + '<p><a href="/">Back</a></p>'
        return HTMLResponse(pages.page("Scope requests", body))

    async def decide(request):
        number = request.path_params["number"]
        try:
            form = await dash._form(request)
            choice = desk.decide(dash._token(request), number, form.get("choice", ""),
                                 form.get("why", ""))
        except (Denied, ValueError) as error:
            return dash._show(request, f"Not done: {error}", 403)
        return dash._show(request, f"Decided: {choice}.")

    return [Route("/scope", listing),
            Route("/scope/{number:int}/decide", decide, methods=["POST"])]