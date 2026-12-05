"""Plain HTML for the control panel. Everything shown is escaped."""

from html import escape as e

STYLE = """:root{--bg:#f4f6fb;--card:#fff;--ink:#1c2230;--muted:#5b6475;--line:#e3e6ee;--brand:#2563eb;--good:#15803d;--bad:#b91c1c}
*{box-sizing:border-box}
body{margin:0;background:var(--bg);color:var(--ink);font:15px/1.5 system-ui,-apple-system,"Segoe UI",Roboto,sans-serif}
.top{background:linear-gradient(90deg,#1e3a8a,#4f46e5);color:#fff;padding:.75rem 1.4rem;display:flex;gap:1.3rem;align-items:center;flex-wrap:wrap}
.top b{font-size:1.05rem;margin-right:auto}
.top a{color:#e0e7ff;text-decoration:none;font-weight:600}.top a:hover{color:#fff;text-decoration:underline}
main{max-width:1100px;margin:1.3rem auto 3rem;padding:0 1rem}
h1{font-size:1.8rem;margin:.3rem 0 1rem}
h2{font-size:.95rem;text-transform:uppercase;letter-spacing:.06em;color:var(--muted);margin:1.9rem 0 .6rem}
a{color:var(--brand)}
table{border-collapse:separate;border-spacing:0;width:100%;margin:.4rem 0;background:var(--card);border-radius:12px;overflow:hidden;box-shadow:0 2px 12px rgba(20,30,60,.07)}
th{background:#eef2fb;color:var(--muted);font-weight:600;font-size:.85rem}
td,th{padding:.6rem .8rem;text-align:left;border-bottom:1px solid var(--line);vertical-align:top}
tr:last-child td{border-bottom:0}tr:hover td{background:#f8faff}
.ok,.bad{border-radius:12px;padding:1rem 1.2rem;font-weight:700;font-size:1.1rem;margin:.6rem 0}
.ok{background:#dcfce7;color:#14532d;border-left:7px solid var(--good)}
.bad{background:#fee2e2;color:#7f1d1d;border-left:7px solid var(--bad)}
.warn{background:#fef9c3;color:#713f12;border-radius:10px;padding:.65rem 1rem;border-left:7px solid #eab308}
button{font:inherit;font-weight:600;padding:.38rem .95rem;border-radius:8px;border:1px solid #c7cede;background:#fff;color:var(--ink);cursor:pointer;transition:all .15s}
button:hover{border-color:var(--brand);color:var(--brand);box-shadow:0 2px 8px rgba(37,99,235,.15)}
.stop{background:var(--bad);border-color:var(--bad);color:#fff}.stop:hover{color:#fff;filter:brightness(1.1)}
input{font:inherit;padding:.38rem .65rem;border:1px solid #c7cede;border-radius:8px;margin:0 .3rem .3rem 0;background:#fff}
input:focus{outline:2px solid #93b4f5;border-color:var(--brand)}
form.inline{display:inline-flex;align-items:center;gap:.3rem;flex-wrap:wrap;margin:.15rem .3rem .15rem 0}
pre{background:var(--card);border:1px solid var(--line);border-radius:12px;padding:1.1rem 1.3rem;white-space:pre-wrap;font:13px/1.6 ui-monospace,Consolas,monospace;box-shadow:0 2px 12px rgba(20,30,60,.06)}
ul{background:var(--card);border-radius:12px;padding:.8rem 1rem .8rem 2.2rem;box-shadow:0 2px 12px rgba(20,30,60,.06)}
li{margin:.25rem 0}
.card{background:var(--card);border-radius:16px;padding:1.6rem 1.8rem;max-width:440px;box-shadow:0 8px 30px rgba(20,30,60,.12)}
.card input{display:block;width:100%;margin-top:.3rem}.card button{width:100%;padding:.6rem;background:var(--brand);color:#fff;border-color:var(--brand)}"""

NAV = ('<a href="/">Home</a><a href="/srs">SRS cases</a><a href="/scope">Scope requests</a>'
       '<a href="/report">Daily report</a>')


def page(title: str, body: str, message: str = "", nav: bool = True) -> str:
    note = f'<p class="warn">{e(message)}</p>' if message else ""
    inner = body if nav else f"<div class=card>{body}</div>"
    return (f"<!doctype html><html><head><meta charset=utf-8>"
            f"<meta name=viewport content='width=device-width, initial-scale=1'><title>{e(title)}</title>"
            f"<style>{STYLE}</style></head><body><div class=top><b>🛎️ Agency Inquiry Desk · Staff</b>"
            f"{NAV if nav else ''}</div><main><h1>{e(title)}</h1>{note}{inner}</main></body></html>")


def login_page(message: str = "") -> str:
    return page("Staff login", """<form method=post action=/login>
<p>Name <input name=username autocomplete=username></p>
<p>Password <input name=password type=password autocomplete=current-password></p>
<p>Code from your phone <input name=code inputmode=numeric autocomplete=one-time-code></p>
<button>Log in</button></form>""", message, nav=False)


def form(action: str, csrf: str, fields: str, label: str, css: str = "") -> str:
    return (f'<form class=inline method=post action="{e(action)}"><input type=hidden name=csrf value="{e(csrf)}">'
            f'{fields}<button class="{css}">{e(label)}</button></form>')


def table(headers: list[str], rows: list[list[str]]) -> str:
    """Cells are HTML already (escaped by the caller)."""
    head = "".join(f"<th>{e(h)}</th>" for h in headers)
    body = "".join("<tr>" + "".join(f"<td>{c}</td>" for c in r) + "</tr>" for r in rows)
    return f"<table><tr>{head}</tr>{body}</table>" if rows else "<p>Nothing here.</p>"


def home(data: dict, csrf: str, who: str, can: set[str], message: str = "") -> str:
    h = data["health"]
    status = (f'<div class=ok>All green. Mode: {e(h["mode"])}. {h["queue_size"]} waiting for approval.</div>'
              if h["ok"] else
              f'<div class=bad>RED: {e("; ".join(h["problems"]))}. Mode: {e(h["mode"])}.</div>')
    out = [status, f"<p>Logged in as {e(who)}. "
           + form("/logout", csrf, "", "Log out") + ' <a href="/report">Daily report</a> <a href="/srs">SRS cases</a> <a href="/scope">Scope requests</a> '
           + ('<a href="/audit">Audit timeline</a>' if "read_audit" in can else "") + "</p>"]
    if "emergency_stop" in can:
        out.append(form("/stop", csrf, '<input name=reason placeholder="reason" required>',
                        "EMERGENCY STOP", "stop"))
    if "resume_system" in can:
        out.append(form("/resume", csrf, "", "Resume after stop") + form(
            "/reauth", csrf, '<input name=password type=password placeholder="password again">',
            "Confirm password"))
    if "set_mode" in can:
        out.append("<h2>Mode</h2>" + "".join(form("/mode", csrf, f'<input type=hidden name=mode value={m}>'
                                                  '<input name=reason placeholder="reason" required>', m)
                                              for m in ("normal", "safe", "maintenance")))
    out.append("<h2>Alerts</h2>" + table(["When", "Kind", "Detail", "Seen by", ""], [
        [e(a["at"][:16]), e(a["kind"]), e(a["detail"]), e(a["seen_by"] or ""),
         "" if a["seen_by"] or "ack_alert" not in can else form("/ack", csrf, f"<input type=hidden name=id value={a['id']}>", "Seen")]
        for a in data["alerts"]]))
    out.append("<h2>Approval queue</h2>" + table(["#", "What", "Case", "Waiting (h)", "Reasons", ""], [
        [str(q["id"]), e(f'{q["item"]} v{q["version"]}'), e(q["case_id"] or ""), f'{q["age_hours"]:.1f}',
         e("; ".join(map(str, q["reasons"]))), f'<a href="/approval/{q["id"]}">Open</a>'] for q in data["queue"]]))
    out.append("<h2>Cases</h2>" + table(["Case", "Stage", "Opened", ""], [
        [e(c["case_id"]), e(c["status"]), e(c["opened"][:10]),
         (form("/takeover", csrf, f'<input type=hidden name=case value="{e(c["case_id"])}"><input name=reason placeholder="reason" required>', "Take over")
          if "takeover_case" in can else "")
         + (form("/restart", csrf, f'<input type=hidden name=case value="{e(c["case_id"])}">', "Restart")
            if "restart_case" in can else "")] for c in data["cases"]]))
    out.append("<h2>Agents</h2>" + table(["Agent", "Team", "State", "Errors 24h", ""], [
        [e(a["agent"]), e(a["team"]), e(a["state"] + (f' ({a["reason"]})' if a["reason"] else "")), str(a["errors_24h"]),
         (form("/pause", csrf, f'<input type=hidden name=kind value=agent><input type=hidden name=name value="{e(a["agent"])}"><input name=reason placeholder="reason" required>', "Pause")
          + form("/unpause", csrf, f'<input type=hidden name=kind value=agent><input type=hidden name=name value="{e(a["agent"])}">', "Unpause")
          if "pause_agent" in can else "")] for a in data["agents"]]))
    c = data["cost"]
    out.append(f'<h2>Cost (USD)</h2><p class="{"warn" if c["warning"] else ""}">Today {c["daily"]:.3f} of {c["caps"]["daily"]}; '
               f'total {c["total"]:.3f} of {c["caps"]["total"]}; per-case cap {c["caps"]["per_case"]}.</p>'
               + table(["Case", "Spent"], [[e(k), f"{v:.3f}"] for k, v in c["per_case"].items()]))
    s = data["security"]
    out.append(f'<h2>Security (last 24 h)</h2><p>Refused actions: {s["refused_24h"]}. Quarantined emails: '
               f'{s["quarantined_emails_24h"]}. Blocked senders: {s["blocked_senders"]}. Quarantined cases: '
               f'{e(", ".join(s["quarantined_cases"]) or "none")}.</p>')
    if "send_feedback" in can:
        out.append("<h2>Feedback: this answer was wrong</h2>" + form(
            "/feedback", csrf, '<input name=agent placeholder="agent name" required><input name=case placeholder="case (optional)">'
            '<input name=note placeholder="what was wrong" size=40 required>', "Send"))
    return page("Control panel", "".join(out), message)
