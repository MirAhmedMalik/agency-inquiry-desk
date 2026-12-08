"""Client data screens (spec 16.3): staff see what is held about one client and, with a second
Owner, delete it. The work is done by shared/management/client_rights.py; this file only draws
pages. Looking is logged there. Deleting needs an Owner, a re-entered password and a second Owner."""

from html import escape

from starlette.responses import HTMLResponse
from starlette.routing import Route

from shared.auth import Denied
from shared.auth.approvals import Target, content_hash
from shared.database import connect
from shared.management import client_rights

ACTION = "approve_data_deletion"


def cases(db_path) -> list[tuple[str, str, str]]:
    with connect(db_path) as db:
        return [tuple(str(x) for x in row) for row in db.execute(
            "SELECT case_id, status, opened FROM cases ORDER BY opened DESC")]


def waiting(db_path, case_id: str, number: int | None = None):
    """The deletion request that is waiting for this case: (id, version), or None."""
    sql = "SELECT id, version FROM approvals WHERE action = ? AND case_id = ? AND status = 'waiting'"
    args: tuple = (ACTION, case_id)
    if number is not None:
        sql, args = sql + " AND id = ?", args + (number,)
    with connect(db_path) as db:
        return db.execute(sql + " ORDER BY id DESC LIMIT 1", args).fetchone()


def target_for(case_id: str, version: int = 1) -> Target:
    return Target(ACTION, case_id, "erase", version, content_hash(client_rights.request_text(case_id)))


def ask_to_erase(auth, approvals, token: str, case_id: str, form: dict) -> str:
    auth.reenter_password(token, form["password"])
    number, _ = client_rights.propose_erase(approvals, token, case_id)
    return f"Deletion of {case_id} asked for as request {number}. A second Owner must approve it."


def approve_erase(auth, approvals, token: str, case_id: str, form: dict, db_path) -> str:
    number = int(form["number"])
    row = waiting(db_path, case_id, number)
    if row is None:
        raise ValueError("no waiting deletion request for this case")
    auth.reenter_password(token, form["password"])
    target = target_for(case_id, row[1])
    secret = approvals.decide(token, number, target.content_hash, True)
    done = client_rights.erase(approvals, secret, target, case_id)
    return "Deleted. " + ", ".join(f"{table} {count}" for table, count in done.items())


def reject_erase(auth, approvals, token: str, case_id: str, form: dict, db_path) -> str:
    number = int(form["number"])
    reason = form.get("reason", "").strip()
    if not reason:
        raise ValueError("say why you reject it")
    row = waiting(db_path, case_id, number)
    if row is None:
        raise ValueError("no waiting deletion request for this case")
    auth.reenter_password(token, form["password"])
    target = target_for(case_id, row[1])
    approvals.decide(token, number, target.content_hash, False, reason)
    return f"Deletion request {number} for {case_id} rejected. It can be asked for again."


def block_sender(panel, token: str, case_id: str, form: dict, db_path) -> str:
    reason = form.get("reason", "").strip()
    if not reason:
        raise ValueError("write why")
    with connect(db_path) as db:
        row = db.execute("SELECT p.sender_key FROM cases c JOIN contacts p ON p.id = c.contact_id"
                         " WHERE c.case_id = ?", (case_id,)).fetchone()
    if row is None:
        raise ValueError("no such case")
    if str(row[0]).startswith("erased"):
        raise ValueError("this client's data was deleted, there is nothing to block")
    panel.block_sender(token, row[0], reason[:300])
    return f"The sender of {case_id} is blocked. New emails from them are ignored."


def is_blocked(db_path, case_id: str) -> bool:
    with connect(db_path) as db:
        return db.execute("SELECT 1 FROM cases c JOIN contacts p ON p.id = c.contact_id JOIN blocked_senders b"
                          " ON b.sender_key = p.sender_key WHERE c.case_id = ?", (case_id,)).fetchone() is not None


def unblock_sender(panel, token: str, case_id: str, form: dict, db_path) -> str:
    reason = form.get("reason", "").strip()
    if not reason:
        raise ValueError("write why")
    with connect(db_path) as db:
        row = db.execute("SELECT p.sender_key FROM cases c JOIN contacts p ON p.id = c.contact_id"
                         " WHERE c.case_id = ?", (case_id,)).fetchone()
    if row is None:
        raise ValueError("no such case")
    panel.unblock_sender(token, row[0], reason[:300])
    return f"The sender of {case_id} is unblocked. New emails from them are read again."


def routes(dash, rights) -> list[Route]:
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
        rows = [[f'<a href="/client/{escape(c)}">{escape(c)}</a>', pages.badge(s), escape(o[:10])]
                for c, s, o in cases(rights.db_path)]
        body = pages.table(["Case", "Status", "Opened"], rows) if rows else "<p>No cases yet.</p>"
        return HTMLResponse(pages.page("Client data", body + '<p><a href="/">Back</a></p>'))

    async def show(request):
        token, case = signed_in(request), request.path_params["case"]
        if token is None:
            return dash._show(request)
        try:
            seen = client_rights.view(rights.approvals, rights.box, token, case)
        except (Denied, ValueError) as error:
            return dash._show(request, f"Not allowed: {error}", 403)
        mails = "".join(f"<pre>{escape(m)}</pre>" for m in seen["emails"])
        facts = "".join(f"<li>{escape(str(i))}: {escape(str(v))}</li>" for i, v in seen["facts"])
        body = (f"<p>Address: {escape(str(seen['address']))}<br>Opened: {escape(str(seen['opened']))}</p>"
                f"<h2>What the client wrote</h2>{mails or '<p>Nothing held.</p>'}"
                f"<h2>What we saved about the client</h2>{'<ul>' + facts + '</ul>' if facts else '<p>Nothing held.</p>'}")
        if seen["status"] != "erased":
            csrf, safe = csrf_for(token), escape(case)
            password = '<input type=password name=password placeholder="your password again" required>'
            pending = waiting(rights.db_path, case)
            if pending:
                form = pages.form(f"/client/{safe}/approve_erase", csrf,
                                  f"<input type=hidden name=number value={pending[0]}>{password}",
                                  "Approve and delete")
                form += pages.form(f"/client/{safe}/reject_erase", csrf,
                                   f"<input type=hidden name=number value={pending[0]}>{password}"
                                   '<input name=reason placeholder="why reject" required>',
                                   "Reject")
            else:
                form = pages.form(f"/client/{safe}/request_erase", csrf, password,
                                  "Ask to delete this client's data")
            body += ("<h2>Delete this client's data</h2><p>This removes the address and everything the "
                     "client wrote. The case number and the audit log stay. A first Owner asks and a "
                     "second Owner approves. A wrong password ends your session.</p>" + form)
        may_block = seen["status"] != "erased" and "block_sender" in dash.ctx.auth.allowed_actions(token)[1]
        if may_block and is_blocked(rights.db_path, case):
            body += ("<h2>This sender is blocked</h2><p>New emails from this address are ignored.</p>"
                     + pages.form(f"/client/{escape(case)}/unblock_sender", csrf_for(token),
                                  '<input name=reason placeholder="why" required>', "Unblock this sender"))
        elif may_block:
            body += ("<h2>Block this sender</h2><p>New emails from this address are ignored.</p>"
                     + pages.form(f"/client/{escape(case)}/block_sender", csrf_for(token),
                                  '<input name=reason placeholder="why" required>', "Block this sender"))
        body += '<p><a href="/client">Back</a></p>'
        return HTMLResponse(pages.page(f"Client data {case}", body, lead=pages.badge(seen["status"])))

    def act(run):
        async def handler(request):
            case = request.path_params["case"]
            try:
                form = await dash._form(request)
                message = run(case, form, dash._token(request))
            except (Denied, ValueError, KeyError) as error:
                return dash._show(request, f"Not done: {error}", 403 if isinstance(error, Denied) else 400)
            return dash._show(request, message)
        return handler

    auth = lambda: dash.ctx.auth
    return [Route("/client", listing), Route("/client/{case}", show),
            Route("/client/{case}/request_erase", act(
                lambda case, form, token: ask_to_erase(auth(), rights.approvals, token, case, form)),
                methods=["POST"]),
            Route("/client/{case}/approve_erase", act(
                lambda case, form, token: approve_erase(auth(), rights.approvals, token, case, form,
                                                        rights.db_path)), methods=["POST"]),
            Route("/client/{case}/reject_erase", act(
                lambda case, form, token: reject_erase(auth(), rights.approvals, token, case, form,
                                                       rights.db_path)), methods=["POST"]),
            Route("/client/{case}/unblock_sender", act(
                lambda case, form, token: unblock_sender(dash.ctx.panel, token, case, form,
                                                         rights.db_path)), methods=["POST"]),
            Route("/client/{case}/block_sender", act(
                lambda case, form, token: block_sender(dash.ctx.panel, token, case, form,
                                                       rights.db_path)), methods=["POST"])]