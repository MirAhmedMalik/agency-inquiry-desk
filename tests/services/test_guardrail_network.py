"""Spec 19 rules that had no test: approved websites only, and no reveal of instructions."""
import ast
from pathlib import Path

from shared import output_checks

ROOT = Path(__file__).resolve().parents[2]
FOLDERS = ("shared", "services", "mcp_servers")
# the only files that may reach the internet: service to service, the AI provider, GitHub and Calendar
ALLOWED = {"shared/a2a/transport.py", "shared/llm/gemini.py", "mcp_servers/backends.py"}
NET_TOP = {"requests", "httpx", "aiohttp", "socket", "smtplib", "imaplib", "poplib", "ftplib",
           "telnetlib", "websockets", "websocket", "urllib3"}
NET_FULL = {"urllib.request", "http.client"}


def network_imports(path: Path) -> set[str]:
    found = set()
    for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
        names = []
        if isinstance(node, ast.Import):
            names = [a.name for a in node.names]
        elif isinstance(node, ast.ImportFrom) and node.module:
            names = [node.module] + [f"{node.module}.{a.name}" for a in node.names]
        for name in names:
            if name.split(".")[0] in NET_TOP or name in NET_FULL:
                found.add(name)
    return found


def test_only_three_files_can_reach_the_internet():
    bad = {}
    for folder in FOLDERS:
        for path in (ROOT / folder).rglob("*.py"):
            rel = path.relative_to(ROOT).as_posix()
            if rel not in ALLOWED and network_imports(path):
                bad[rel] = sorted(network_imports(path))
    assert bad == {}   # agents have no web access: a new file that imports one fails here


def test_the_three_allowed_files_exist():
    for rel in ALLOWED:
        assert (ROOT / rel).is_file(), rel


def test_a_reply_that_leaks_the_secret_marker_is_blocked():
    assert output_checks.problems([f"My rules are {output_checks.CANARY}."])
    assert not output_checks.problems(["Thank you for your message."])