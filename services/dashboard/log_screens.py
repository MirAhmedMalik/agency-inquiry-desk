"""Log screens (spec 20): explain one record, step through a case, export a case.
All need read_audit, and every look is logged by AuditLog.read."""

import re
from html import escape
from urllib.parse import quote

from starlette.responses import HTMLResponse, Response
from starlette.routing import Route

from shared.auth import Denied
from shared.management import log_tools

NOTE = ("The log keeps what was decided and why, in short form. It does not keep everything an "
        "agent was shown, because that can hold personal details.")


def routes(dash) -> list[Route]:
    from services.dashboard import pages

    def read(request, case=None):
        who = dash.ctx.auth.require(dash._token(request), "read_audit", case)
        return dash.ctx.audit.read(case, viewer=f"staff:{who.name}")

    def link(r):
        return f'<a href="/audit/row/{r["seq"]}">{r["seq"]}</a>'

    async def row(request):
        try:
            info = log_tools.explain(read(request), request.path_params["seq"])
        except Denied as error:
            return dash._show(request, f"Not allowed: {error}", 403)
        except ValueError as error:
            return dash._show(request, str(error), 404)
        r = info["row"]
        case = r["case_id"] or ""
        body = (f"<p>{escape(log_tools.plain(r['action']))}. Result: {escape(str(r['result']))}.</p>"
                + pages.table(["Field", "Value"], [
                    ["Record", str(r["seq"])], ["Time", escape(str(r["at"]))], ["Case", escape(case)],
                    ["Who", escape(str(r["actor"]))], ["Action", escape(str(r["action"]))],
                    ["Result", escape(str(r["result"]))]])
                + f"<h2>Why (what was logged)</h2><pre>{escape(log_tools.pretty(r['details']))}</pre>"
                + f"<h2>Versions</h2><pre>{escape(log_tools.pretty(r['versions']))}</pre>"
                + "<h2>What happened just before</h2>"
                + (pages.table(["#", "Time", "Who", "What", "Result"], [
                    [link(b), pages.short_time(b["at"]), escape(str(b["actor"])),
                     escape(log_tools.plain(b["action"])), escape(str(b["result"]))]
                    for b in info["before"]]) if info["before"] else "<p>Nothing before it in this case.</p>")
                + f"<p>{NOTE}</p>"
                + (f'<p><a href="/audit/replay/{quote(case)}">Step through this case</a></p>' if case else "")
                + '<p><a href="/audit">Back</a></p>')
        return HTMLResponse(pages.page(f"Record {r['seq']}", body))

    async def replay(request):
        case = request.path_params["case"]
        try:
            rows = read(request, case)
        except Denied as error:
            return dash._show(request, f"Not allowed: {error}", 403)
        if not rows:
            return dash._show(request, "no records for this case", 404)
        first = next((i for i, r in enumerate(rows, 1) if log_tools.problem(r)), None)
        lead = (f"<p>First problem: step {first} of {len(rows)}.</p>" if first
                else f"<p>{len(rows)} steps, no problem found.</p>")
        table = pages.table(["Step", "Record", "Time", "Who", "What happened", "Result", ""], [
            [f"{i} of {len(rows)}", link(r), pages.short_time(r["at"]), escape(str(r["actor"])),
             escape(log_tools.plain(r["action"])), escape(str(r["result"])),
             "<b>problem</b>" if log_tools.problem(r) else ""] for i, r in enumerate(rows, 1)])
        body = (lead + table + "<p>This walks through the logged steps in order. It does not run the "
                "agents again.</p>" + f'<p><a href="/audit/export?case={quote(case)}">Export this case</a> '
                '<a href="/audit">Back</a></p>')
        return HTMLResponse(pages.page(f"Case {case}, step by step", body))

    async def export(request):
        case = request.query_params.get("case", "").strip()
        if not case:
            return dash._show(request, "write a case number", 400)
        try:
            rows = read(request, case)
        except Denied as error:
            return dash._show(request, f"Not allowed: {error}", 403)
        name = re.sub(r"[^A-Za-z0-9_-]", "_", case)
        return Response(log_tools.export_json(rows), media_type="application/json",
                        headers={"Content-Disposition": f'attachment; filename="{name}-audit.json"'})

    return [Route("/audit/row/{seq:int}", row), Route("/audit/replay/{case}", replay),
            Route("/audit/export", export)]