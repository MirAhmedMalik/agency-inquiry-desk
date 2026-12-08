"""Hours screens (spec 10.6): staff enter real hours and progress, and the Owner decides on an
overrun. The rules live in services/back_office/after_deal.py; this file only draws pages.
Budget = the estimated hours of the work in the case's latest SRS."""

from html import escape

from starlette.responses import HTMLResponse
from starlette.routing import Route

from services.back_office.after_deal import OPTIONS
from services.dashboard.srs_screens import cases, load_srs
from shared.auth import Denied
from shared.database import connect
from shared.pricing import expected


def budget_hours(deal, case_id: str) -> float:
    return round(sum(expected(g.hours) for g in load_srs(deal, case_id).gaps), 1)


def last_progress(db_path, case_id: str):
    with connect(db_path) as db:
        return db.execute("SELECT hours_used, done_percent, unpriced_hours, at FROM progress"
                          " WHERE case_id = ? ORDER BY id DESC LIMIT 1", (case_id,)).fetchone()


def waiting_decision(db_path, case_id: str):
    with connect(db_path) as db:
        return db.execute("SELECT level FROM overrun_decisions WHERE case_id = ? AND choice IS NULL"
                          " ORDER BY id DESC LIMIT 1", (case_id,)).fetchone()


def past_decisions(db_path, case_id: str) -> list:
    with connect(db_path) as db:
        return db.execute("SELECT level, choice, why, by, at FROM overrun_decisions WHERE case_id = ?"
                          " AND choice IS NOT NULL ORDER BY id DESC", (case_id,)).fetchall()


def save_progress(deal, token: str, case: str, form: dict) -> str:
    budget = budget_hours(deal, case)
    if budget <= 0:
        raise ValueError("this case has no estimated hours")
    deal.record_progress(token, case, float(form["hours_used"]), float(form["done_percent"]),
                         float(form.get("unpriced_hours") or 0))
    alerts = deal.check_overrun(case, budget)
    if not alerts:
        return "Saved. No alert."
    return "Saved. Alerts: " + "; ".join(f"{a.level}: {a.detail}" for a in alerts)


def save_actual(deal, token: str, case: str, form: dict) -> str:
    gap = next((g for g in load_srs(deal, case).gaps if g.req == form["req"]), None)
    if gap is None:
        raise ValueError("unknown requirement")
    deal.record_actual(token, case, gap.req, round(expected(gap.hours), 1), float(form["real"]),
                       form.get("outcome", ""))
    return f"Saved the real hours for {gap.req}."


def save_decision(deal, token: str, case: str, form: dict) -> str:
    deal.decide_overrun(token, case, form.get("choice", ""), form.get("why", ""))
    return "Decision saved."


def routes(dash, deal) -> list[Route]:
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
        rows = []
        for case, state, _ in cases(deal):
            try:
                budget = f"{budget_hours(deal, case)} h"
            except ValueError:
                budget = "no SRS"
            last = last_progress(deal.db_path, case)
            seen = f"{last[0]} h used, {last[1]:.0f}% done" if last else "nothing entered"
            rows.append([f'<a href="/hours/{escape(case)}">{escape(case)}</a>', pages.badge(state),
                         escape(budget), escape(seen)])
        info = deal.accuracy()
        line = (f"<p>Estimate check: {info['projects']} projects with real hours, average error "
                f"{info['average_error_percent']}%. {escape(info['notice'])}</p>")
        body = (pages.table(["Case", "SRS state", "Budget", "Progress"], rows) if rows
                else "<p>No SRS cases yet.</p>")
        return HTMLResponse(pages.page("Hours and progress", line + body + '<p><a href="/">Back</a></p>'))

    async def show(request):
        token, case = signed_in(request), request.path_params["case"]
        if token is None:
            return dash._show(request)
        try:
            budget, gaps = budget_hours(deal, case), load_srs(deal, case).gaps
        except ValueError as error:
            return dash._show(request, f"Not found: {error}", 404)
        allowed = dash.ctx.auth.allowed_actions(token)[1]
        csrf, safe = csrf_for(token), escape(case)
        last = last_progress(deal.db_path, case)
        body = f"<p>Budget: {budget} hours (the estimate for the work in the SRS).</p>"
        if last:
            body += (f"<p>Last entry {escape(str(last[3])[:16])}: {last[0]} hours used, "
                     f"{last[1]:.0f}% done, {last[2]} unpriced hours.</p>")
        else:
            body += "<p>No hours entered yet.</p>"
        if deal.work_blocked(case):
            body += "<p class=warn>Work is stopped until the Owner decides.</p>"
        waiting = waiting_decision(deal.db_path, case)
        if waiting:
            body += f"<h2>Overrun alert ({escape(waiting[0])}): the Owner must decide</h2>"
            if "owner_decide" in allowed:
                choices = "".join(f"<option>{o}</option>" for o in OPTIONS)
                body += pages.form(f"/hours/{safe}/decide", csrf,
                                   f'<select name=choice>{choices}</select>'
                                   '<input name=why placeholder="why (needed)" required>',
                                   "Save the decision")
        if "enter_project_hours" in allowed:
            body += ("<h2>Enter progress</h2>" + pages.form(
                f"/hours/{safe}/progress", csrf,
                '<input name=hours_used type=number step=any min=0 placeholder="hours used so far" required>'
                '<input name=done_percent type=number step=any min=0 max=100 placeholder="percent done" required>'
                '<input name=unpriced_hours type=number step=any min=0 placeholder="unpriced hours (if any)">',
                "Save progress"))
            reqs = "".join(f"<option value=\"{escape(g.req)}\">{escape(g.req)} "
                           f"({expected(g.hours):.1f} h estimated)</option>" for g in gaps)
            body += ("<h2>Enter real hours for one requirement</h2>" + pages.form(
                f"/hours/{safe}/actual", csrf,
                f'<select name=req>{reqs}</select>'
                '<input name=real type=number step=any min=0.1 placeholder="real hours" required>'
                '<input name=outcome placeholder="what happened" required>', "Save real hours"))
        old = past_decisions(deal.db_path, case)
        if old:
            body += "<h2>Decisions so far</h2>" + pages.table(
                ["Level", "Choice", "Why", "By", "When"],
                [[escape(str(x)) for x in (a, b, c, d, str(e)[:16])] for a, b, c, d, e in old])
        body += '<p><a href="/hours">Back</a></p>'
        return HTMLResponse(pages.page(f"Hours {case}", body))

    def act(run):
        async def handler(request):
            case = request.path_params["case"]
            try:
                form = await dash._form(request)
                message = run(dash._token(request), case, form)
            except (Denied, ValueError, KeyError) as error:
                return dash._show(request, f"Not done: {error}", 403 if isinstance(error, Denied) else 400)
            return dash._show(request, message)
        return handler

    return [Route("/hours", listing), Route("/hours/{case}", show),
            Route("/hours/{case}/progress", act(lambda t, c, f: save_progress(deal, t, c, f)), methods=["POST"]),
            Route("/hours/{case}/actual", act(lambda t, c, f: save_actual(deal, t, c, f)), methods=["POST"]),
            Route("/hours/{case}/decide", act(lambda t, c, f: save_decision(deal, t, c, f)), methods=["POST"])]