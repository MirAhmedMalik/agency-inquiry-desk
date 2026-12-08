"""Plain HTML for the control panel. Everything shown is escaped."""

from html import escape as e

STYLE = """:root{color-scheme:dark;--bg:#121008;--card:#1c1910;--ink:#f5f0e1;--muted:#c2b894;--line:#3a3523;--brand:#f2b01e;--good:#4ade80;--bad:#f87171}
*{box-sizing:border-box}
body{margin:0;background:var(--bg);color:var(--ink);font:14px/1.45 system-ui,-apple-system,"Segoe UI",Roboto,sans-serif}
.top{background:#0c0a05;border-bottom:2px solid #c98a00;padding:.5rem 1.2rem;display:flex;gap:1.1rem;align-items:center;flex-wrap:wrap}
.top b{font-size:.95rem;color:var(--brand);margin-right:auto}
.top a{color:#e9e0c8;text-decoration:none;font-weight:600;font-size:.85rem}.top a:hover{color:var(--brand)}
main{max-width:980px;margin:1rem auto 2.5rem;padding:0 1rem}
h1{font-size:1.3rem;margin:.2rem 0 .8rem}
h2{font-size:.75rem;text-transform:uppercase;letter-spacing:.08em;color:var(--muted);margin:1.4rem 0 .45rem}
h3{font-size:.9rem;color:var(--brand);margin:1rem 0 .3rem}
a{color:var(--brand)}
table{border-collapse:separate;border-spacing:0;width:100%;margin:.3rem 0;background:var(--card);border-radius:10px;overflow:hidden;border:1px solid var(--line)}
th{background:#2a2514;color:var(--muted);font-weight:600;font-size:.75rem;text-transform:uppercase;letter-spacing:.05em}
td,th{padding:.45rem .7rem;text-align:left;border-bottom:1px solid var(--line);vertical-align:middle}
tr:last-child td{border-bottom:0}tr:hover td{background:#25210f}
td form.inline{margin:0}
.ok,.bad{border-radius:999px;padding:.2rem .85rem;font-weight:600;font-size:.82rem;margin:0}
.ok{background:#12261a;color:#bbf7d0;border:1px solid var(--good)}
.bad{background:#2e1313;color:#fecaca;border:1px solid var(--bad)}
.head{display:flex;align-items:center;gap:.9rem;flex-wrap:wrap;margin:.2rem 0 .8rem}.head h1{margin:0}
.who{display:inline-flex;align-items:center;gap:.7rem;color:var(--muted);font-size:.85rem}.who form{margin:0}
.chips{color:var(--muted)}
.warn{background:#3a2d08;color:#fde68a;border-radius:8px;padding:.45rem .8rem;border-left:5px solid var(--brand)}
.b{display:inline-block;padding:.05rem .6rem;border-radius:999px;font-size:.75rem;font-weight:600}
.b-g{background:#12301c;color:#86efac}.b-a{background:#3d2f06;color:#fcd34d}.b-r{background:#3f1515;color:#fca5a5}.b-n{background:#2b2820;color:#cfc6ae}
button{font:inherit;font-size:.85rem;font-weight:600;padding:.25rem .75rem;border-radius:7px;border:1px solid #5a5236;background:#262214;color:var(--ink);cursor:pointer}
button:hover{border-color:var(--brand);color:var(--brand)}
.stop{background:#b91c1c;border-color:#b91c1c;color:#fff}.stop:hover{color:#fff;filter:brightness(1.15)}
input,select{font:inherit;font-size:.85rem;padding:.25rem .55rem;border:1px solid #5a5236;border-radius:7px;margin:0 .25rem .25rem 0;background:#0f0d07;color:var(--ink)}
input::placeholder{color:#9a906f}
input:focus,select:focus{outline:2px solid #a87800;border-color:var(--brand)}
form.inline{display:inline-flex;align-items:center;gap:.3rem;flex-wrap:wrap;margin:.1rem .3rem .1rem 0}
form.inline input{margin:0}
pre{background:var(--card);border:1px solid var(--line);border-radius:10px;padding:.9rem 1.1rem;white-space:pre-wrap;font:13px/1.55 ui-monospace,Consolas,monospace;color:var(--ink)}
ul{background:var(--card);border:1px solid var(--line);border-radius:10px;padding:.7rem 1rem .7rem 2rem}
li{margin:.2rem 0}
details{background:var(--card);border:1px solid var(--line);border-radius:10px;margin:.5rem 0}
summary{cursor:pointer;padding:.5rem .9rem;font-weight:600;font-size:.8rem;text-transform:uppercase;letter-spacing:.06em;color:var(--muted)}
summary:hover{color:var(--brand)}
details[open]>summary{border-bottom:1px solid var(--line);color:var(--ink)}
details>p,details>form{margin:.6rem .9rem}
details>table{margin:0;border:0;border-radius:0}
details.m{background:none;border:0;margin:0}
details.m>summary{padding:0;text-transform:none;letter-spacing:0;font-size:.85rem;color:var(--brand);display:inline-block}
details.m[open]>summary{border:0;margin-bottom:.3rem}
details.m>form{margin:.2rem 0}
.card{background:var(--card);border:1px solid var(--line);border-radius:14px;padding:1.4rem 1.6rem;max-width:400px;margin:1.5rem auto}
pre{max-height:62vh;overflow:auto}
.solo .head{justify-content:center;margin-top:2.2rem}.solo .head h1{font-size:1.6rem}
.go{background:var(--brand);border-color:var(--brand);color:#1a1405}.go:hover{color:#1a1405;filter:brightness(1.1)}
.card input{display:block;width:100%;margin-top:.3rem}.card button{width:100%;padding:.5rem;background:var(--brand);color:#1a1405;border-color:var(--brand)}"""

NAV = ('<a href="/">Home</a><a href="/srs">SRS cases</a><a href="/scope">Scope requests</a>'
       '<a href="/report">Daily report</a><a href="/client">Client data</a><a href="/hours">Hours</a>')


def page(title: str, body: str, message: str = "", nav: bool = True, lead: str = "", top_right: str = "") -> str:
    note = f'<p class="warn">{e(message)}</p>' if message else ""
    inner = body if nav else f"<div class=card>{body}</div>"
    right = f"<span class=who>{top_right}</span>" if top_right else ""
    return (f"<!doctype html><html><head><meta charset=utf-8>"
            f"<meta name=viewport content='width=device-width, initial-scale=1'><title>{e(title)}</title>"
            f"<style>{STYLE}</style></head><body><div class=top><b>🛎️ Agency Inquiry Desk · Staff</b>"
            f"{NAV if nav else ''}{right}</div><main{'' if nav else ' class=solo'}><div class=head><h1>{e(title)}</h1>{lead}</div>{note}{inner}</main></body></html>")


def login_page(message: str = "") -> str:
    return page("Staff login", """<form method=post action=/login>
<p>Name <input name=username autocomplete=username></p>
<p>Password <input name=password type=password autocomplete=current-password></p>
<p>Code from your phone <input name=code inputmode=numeric autocomplete=one-time-code></p>
<button>Log in</button></form>""", message, nav=False)


def form(action: str, csrf: str, fields: str, label: str, css: str = "") -> str:
    return (f'<form class=inline method=post action="{e(action)}"><input type=hidden name=csrf value="{e(csrf)}">'
            f'{fields}<button class="{css}">{e(label)}</button></form>')


def short_time(value) -> str:
    """ISO timestamp -> '5 Dec 18:45'. Anything unreadable is shown as it is."""
    from datetime import datetime
    text = str(value or "")
    try:
        d = datetime.fromisoformat(text.replace("Z", "+00:00"))
        return e(f"{d.day} {d:%b %H:%M}")
    except ValueError:
        return e(text[:16].replace("T", " "))


def badge(state) -> str:
    """Coloured pill for a state word: green = fine, amber = waiting, red = problem, grey = other."""
    text = str(state or "")
    low = text.lower()
    if any(w in low for w in ("reject", "fail", "stop", "quarantin", "error", "needs_human", "blocked")):
        css = "b-r"
    elif any(w in low for w in ("wait", "pending", "hold", "pause", "review", "open", "draft", "approval")):
        css = "b-a"
    elif any(w in low for w in ("ready", "approv", "done", "complete", "release", "running", "active", "ok", "green", "signed")):
        css = "b-g"
    else:
        css = "b-n"
    return f'<span class="b {css}">{e(text)}</span>'


def resume_box(csrf: str) -> str:
    """Shown only while the emergency stop is on. The password field appears after one click."""
    ask = form("/resume_now", csrf, '<input name=password type=password placeholder="your password, to allow resume" size=28 required>',
               "Resume now", "go")
    return f"<details class=m><summary>Resume after stop</summary>{ask}</details>"


def fold(title: str, inner: str) -> str:
    """A closed section that opens on one click."""
    return f"<details><summary>{e(title)}</summary>{inner}</details>"


def manage(inner: str) -> str:
    """Small 'Manage' link that opens the row's buttons. Nothing to show = nothing drawn."""
    return f"<details class=m><summary>Manage</summary>{inner}</details>" if inner else ""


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
    right = (e(who) + " "
           + form("/logout", csrf, "", "Log out") + " "
           + "")
    right = ('<a href="/audit">Audit timeline</a> ' if "read_audit" in can else "") + right
    out = []
    if "emergency_stop" in can:
        out.append(form("/stop", csrf, '<input name=reason placeholder="why stop everything" size=28 required>',
                        "EMERGENCY STOP", "stop"))
    if "resume_system" in can and any("emergency stop" in str(p) for p in h["problems"]):
        out.append(resume_box(csrf))
    if "set_mode" in can:
        out.append("<details><summary>Mode</summary>" + "".join(form("/mode", csrf, f'<input type=hidden name=mode value={m}>'
                                                  f'<input name=reason placeholder="why switch to {m} mode" size=24 required>', m)
                                              for m in ("normal", "safe", "maintenance")) + "</details>")
    if data["alerts"]: out.append("<h2>Alerts</h2>" + table(["When", "Kind", "Detail", "Seen by", ""], [
        [short_time(a["at"]), e(a["kind"]), e(a["detail"]), e(a["seen_by"] or ""),
         "" if a["seen_by"] or "ack_alert" not in can else form("/ack", csrf, f"<input type=hidden name=id value={a['id']}>", "Seen")]
        for a in data["alerts"]]))
    out.append("<h2>Approval queue</h2>" + table(["#", "What", "Case", "Waiting (h)", "Reasons", ""], [
        [str(q["id"]), e(f'{q["item"]} v{q["version"]}'), e(q["case_id"] or ""), f'{q["age_hours"]:.1f}',
         e("; ".join(map(str, q["reasons"]))), f'<a href="/approval/{q["id"]}">Open</a>'] for q in data["queue"]]))
    out.append("<h2>Cases</h2>" + table(["Case", "Stage", "Opened", ""], [
        [e(c["case_id"]), badge(c["status"]), short_time(c["opened"]),
         manage((form("/takeover", csrf, f'<input type=hidden name=case value="{e(c["case_id"])}"><input name=reason placeholder="why take over this case" size=24 required>', "Take over")
          if "takeover_case" in can else "")
         + (form("/restart", csrf, f'<input type=hidden name=case value="{e(c["case_id"])}">', "Restart")
            if "restart_case" in can else ""))] for c in data["cases"]]))
    out.append(fold("Agents", table(["Agent", "Team", "State", "Errors 24h", ""], [
        [e(a["agent"]), e(a["team"]), badge(a["state"]) + (e(f' ({a["reason"]})') if a["reason"] else ""), str(a["errors_24h"]),
         (manage(form("/pause", csrf, f'<input type=hidden name=kind value=agent><input type=hidden name=name value="{e(a["agent"])}"><input name=reason placeholder="why pause this agent" size=24 required>', "Pause")
          + form("/unpause", csrf, f'<input type=hidden name=kind value=agent><input type=hidden name=name value="{e(a["agent"])}">', "Unpause"))
          if "pause_agent" in can else "")] for a in data["agents"]])))
    c = data["cost"]
    out.append(fold("Cost (USD)", f'<p class="{"warn" if c["warning"] else ""}">Today {c["daily"]:.3f} of {c["caps"]["daily"]}; '
               f'total {c["total"]:.3f} of {c["caps"]["total"]}; per-case cap {c["caps"]["per_case"]}.</p>'
               + table(["Case", "Spent"], [[e(k), f"{v:.3f}"] for k, v in c["per_case"].items()])))
    s = data["security"]
    out.append(fold("Security (last 24 h)", f'<p>Refused actions: {s["refused_24h"]}. Quarantined emails: '
               f'{s["quarantined_emails_24h"]}. Blocked senders: {s["blocked_senders"]}. Quarantined cases: '
               f'{e(", ".join(s["quarantined_cases"]) or "none")}.</p>'))
    if "send_feedback" in can:
        out.append(fold("Feedback: this answer was wrong", form(
            "/feedback", csrf, '<input name=agent placeholder="agent name" required><input name=case placeholder="case (optional)">'
            '<input name=note placeholder="what was wrong" size=40 required>', "Send")))
    return page("Control panel", "".join(out), message, lead=status, top_right=right)
