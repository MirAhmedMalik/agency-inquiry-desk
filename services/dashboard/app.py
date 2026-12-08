"""The control panel web app. Local only: it answers only to localhost, keeps the
session in an HttpOnly cookie, and checks a CSRF code on every change. Staff log in
with password and phone code. All permission checks are in StaffAuth.require.
"""

import hashlib
import hmac
from html import escape

from starlette.applications import Starlette
from starlette.middleware import Middleware
from starlette.middleware.base import BaseHTTPMiddleware
from starlette.requests import Request
from starlette.responses import HTMLResponse, PlainTextResponse, RedirectResponse, Response
from starlette.routing import Route

from services.dashboard import pages
from shared.auth import Denied

LOCAL_HOSTS = {"127.0.0.1", "localhost", "[::1]"}


def csrf_for(token: str) -> str:
    return hmac.new(token.encode(), b"csrf", hashlib.sha256).hexdigest()


def host_name(header: str) -> str:
    """The host without its port ('[::1]:8703' -> '[::1]')."""
    if header.startswith("["):
        return header.split("]")[0] + "]"
    return header.rsplit(":", 1)[0] if ":" in header else header


class LocalOnly(BaseHTTPMiddleware):
    """Refuses any other computer, and adds the safety headers."""

    async def dispatch(self, request: Request, call_next):
        if host_name(request.headers.get("host", "")) not in LOCAL_HOSTS:
            return PlainTextResponse("local only", status_code=403)
        response = await call_next(request)
        response.headers["Cache-Control"] = "no-store"
        response.headers["X-Frame-Options"] = "DENY"
        response.headers["Content-Security-Policy"] = "default-src 'self'; style-src 'unsafe-inline'; form-action 'self'"
        return response


class Dashboard:
    """ctx holds auth, panel, overview, queue (ApprovalQueue) and audit."""

    def __init__(self, ctx):
        self.ctx = ctx

    def _token(self, request: Request) -> str:
        return request.cookies.get("session", "")

    async def _form(self, request: Request) -> dict:
        data = {k: str(v) for k, v in (await request.form()).items()}
        token = self._token(request)
        if not token or not hmac.compare_digest(data.get("csrf", ""), csrf_for(token)):
            raise Denied("this page is out of date; reload it")
        return data

    def _show(self, request: Request, message: str = "", code: int = 200) -> Response:
        c = self.ctx
        token = self._token(request)
        try:
            c.auth.require(token, "view_dashboard")
        except Denied:
            return HTMLResponse(pages.login_page(message), status_code=200 if not token else 401)
        who, can = c.auth.allowed_actions(token)
        data = {"health": c.overview.health(), "alerts": c.overview.alerts(), "queue": c.queue.waiting(),
                "cases": c.overview.cases(), "agents": c.overview.agents(), "cost": c.overview.cost(),
                "security": c.overview.security()}
        return HTMLResponse(pages.home(data, csrf_for(token), who.name, can, message), status_code=code)

    async def home(self, request: Request) -> Response:
        return self._show(request)

    async def login(self, request: Request) -> Response:
        form = await request.form()
        try:
            token = self.ctx.auth.login(str(form.get("username", "")), str(form.get("password", "")),
                                        str(form.get("code", "")))
        except Denied as error:
            return HTMLResponse(pages.login_page(str(error)), status_code=401)
        response = RedirectResponse("/", status_code=303)
        response.set_cookie("session", token, httponly=True, samesite="strict", path="/")
        return response

    async def logout(self, request: Request) -> Response:
        try:
            await self._form(request)
            self.ctx.auth.logout(self._token(request))
        except Denied:
            pass
        response = RedirectResponse("/", status_code=303)
        response.delete_cookie("session")
        return response

    def act(self, run):
        """A POST that changes something: check CSRF, run, and show the result."""
        async def handler(request: Request) -> Response:
            try:
                form = await self._form(request)
                message = run(self._token(request), form) or "Done."
            except (Denied, ValueError, KeyError) as error:
                return self._show(request, f"Not done: {error}", 403 if isinstance(error, Denied) else 400)
            return self._show(request, message)
        return handler

    async def approval(self, request: Request) -> Response:
        number = request.path_params["number"]
        token = self._token(request)
        try:
            view = self.ctx.queue.view(token, number)
        except Denied as error:
            return self._show(request, f"Not allowed: {error}", 403)
        csrf, seen = csrf_for(token), escape(view["content_hash"])
        reasons = "".join(f'<span class="b b-a">{escape(str(r))}</span> ' for r in view["reasons"])
        body = (f"<p class=chips>Needs a human because: {reasons}</p>"
                f"<h2>Exactly what will be approved</h2><pre>{escape(view['content'])}</pre>"
                + (f"<h2>Changes since the last version</h2><pre>{escape(view['changes'])}</pre>" if view["changes"] else "")
                + '<p><a href="/">Back</a></p>')
        buttons = (pages.form(f"/approval/{number}/approve", csrf, f"<input type=hidden name=seen value={seen}>", "Approve", "go")
                   + pages.form(f"/approval/{number}/reject", csrf, f"<input type=hidden name=seen value={seen}>"
                                '<input name=reason placeholder="why" required>', "Reject"))
        return HTMLResponse(pages.page(f"Approval {number}", body, lead=buttons))

    def decide(self, approve: bool):
        async def handler(request: Request) -> Response:
            number = request.path_params["number"]
            try:
                form = await self._form(request)
                self.ctx.queue.decide(self._token(request), number, form.get("seen", ""), approve,
                                      form.get("reason", ""))
            except (Denied, ValueError) as error:
                return self._show(request, f"Not done: {error}", 403)
            return self._show(request, "Approved." if approve else "Rejected.")
        return handler

    async def timeline(self, request: Request) -> Response:
        """Case timeline from the audit log. Needs read_audit; looking is itself logged."""
        token, case = self._token(request), request.query_params.get("case") or None
        try:
            who = self.ctx.auth.require(token, "read_audit", case)
        except Denied as error:
            return self._show(request, f"Not allowed: {error}", 403)
        from urllib.parse import quote
        from shared.management import log_tools
        q = request.query_params
        try:
            found = log_tools.search(self.ctx.audit.read(case, viewer=f"staff:{who.name}"),
                                     agent=q.get("agent", ""), event=q.get("event", ""),
                                     start=q.get("from", ""), end=q.get("to", ""))
        except ValueError as error:
            return self._show(request, str(error), 400)
        rows = found[-200:]
        fields = "".join(f'<input name={n} value="{escape(q.get(n, ""))}" placeholder="{h}">'
                         for n, h in (("case", "case number"), ("agent", "who or agent"),
                                      ("event", "what happened"), ("from", "from 2026-12-01"),
                                      ("to", "to 2026-12-31")))
        links = (f'<p><a href="/audit/replay/{quote(case)}">Step through this case</a> '
                 f'<a href="/audit/export?case={quote(case)}">Export this case</a></p>') if case else ""
        body = (f"<form method=get>{fields}<button>Search</button></form>" + links
                + pages.table(["#", "Time", "Case", "Who", "What", "Result"], [
                    [f'<a href="/audit/row/{r["seq"]}">{r["seq"]}</a>', pages.short_time(r["at"]),
                     escape(r["case_id"] or ""), escape(r["actor"]), escape(log_tools.plain(r["action"])),
                     escape(r["result"])] for r in rows])
                + '<p><a href="/">Back</a></p>')
        return HTMLResponse(pages.page("Audit timeline", body))

    async def report(self, request: Request) -> Response:
        try:
            self.ctx.auth.require(self._token(request), "view_reports")
        except Denied as error:
            return self._show(request, f"Not allowed: {error}", 403)
        rows = [[escape(k.replace("_", " ")), escape(str(v))] for k, v in self.ctx.overview.daily_report().items()]
        return HTMLResponse(pages.page("Daily report", pages.table(["Number", "Value"], rows)
                                       + '<p><a href="/">Back</a></p>'))


def build_app(ctx) -> Starlette:
    d, a, p = Dashboard(ctx), ctx.auth, ctx.panel
    actions = {
        "/stop": lambda t, f: a.emergency_stop(t, f["reason"]) or "Everything is stopped.",
        "/resume": lambda t, f: a.resume(t) or "Stop lifted. Agent keys must be issued again.",
        "/reauth": lambda t, f: a.reenter_password(t, f["password"]) or "Password confirmed.",
        "/resume_now": lambda t, f: (a.reenter_password(t, f["password"]), a.resume(t)) and "Stop lifted. Agent keys must be issued again.",
        "/mode": lambda t, f: p.set_mode(t, f["mode"], f["reason"]) or f"Mode is now {f['mode']}.",
        "/pause": lambda t, f: p.pause(t, f["kind"], f["name"], f["reason"]),
        "/unpause": lambda t, f: p.unpause(t, f["kind"], f["name"]),
        "/takeover": lambda t, f: p.take_over(t, f["case"], f["reason"]),
        "/restart": lambda t, f: p.restart_case(t, f["case"]),
        "/ack": lambda t, f: p.acknowledge(t, int(f["id"])),
        "/feedback": lambda t, f: p.feedback(t, f["agent"], f["note"], f.get("case") or None) or "Saved. Thank you.",
    }
    routes = [Route("/", d.home), Route("/login", d.login, methods=["POST"]),
              Route("/logout", d.logout, methods=["POST"]), Route("/audit", d.timeline),
              Route("/report", d.report), Route("/approval/{number:int}", d.approval),
              Route("/approval/{number:int}/approve", d.decide(True), methods=["POST"]),
              Route("/approval/{number:int}/reject", d.decide(False), methods=["POST"])]
    routes += [Route(path, d.act(run), methods=["POST"]) for path, run in actions.items()]
    from services.dashboard import log_screens
    routes += log_screens.routes(d)
    if getattr(ctx, "srs", None) is not None:
        from services.dashboard import srs_screens
        routes += srs_screens.routes(d, ctx.srs)
    if getattr(ctx, "scope", None) is not None:
        from services.dashboard import scope_screens
        routes += scope_screens.routes(d, ctx.scope)
    if getattr(ctx, "clients", None) is not None:
        from services.dashboard import client_screens
        routes += client_screens.routes(d, ctx.clients)
    if getattr(ctx, "after_deal", None) is not None:
        from services.dashboard import hours_screens
        routes += hours_screens.routes(d, ctx.after_deal)
    return Starlette(routes=routes, middleware=[Middleware(LocalOnly)])
