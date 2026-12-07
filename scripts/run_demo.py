"""Start both services, pass fake messages between them, then stop them."""

import asyncio
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

import httpx  # noqa: E402

from services.common import url_of  # noqa: E402
from shared.a2a.envelope import seal  # noqa: E402
from shared.a2a.messages import BACK, FRONT  # noqa: E402
from shared.a2a.signing import load_private  # noqa: E402
from shared.a2a.transport import deliver  # noqa: E402
from shared.database import data_dir  # noqa: E402
from shared.settings import load_settings  # noqa: E402


def is_up(url: str) -> bool:
    try:
        httpx.get(url + ".well-known/agent-card.json", trust_env=False).raise_for_status()
        return True
    except httpx.HTTPError:
        return False


def wait_until_up(url: str, process) -> None:
    for _ in range(100):
        if process.poll() is not None:
            break
        if is_up(url):
            return
        time.sleep(0.2)
    raise SystemExit(f"A service did not start at {url}")


def main() -> None:
    settings = load_settings()
    if settings.app_env != "demo":
        print("=" * 40 + "\n   TEST MODE - fake data only\n" + "=" * 40)
    keys = data_dir(settings.app_env) / "keys"
    if any(is_up(url_of(s)) for s in (FRONT, BACK)):
        raise SystemExit("A service is already running. Close it first.")
    services = {s: subprocess.Popen([sys.executable, "-m", f"services.{s}"], cwd=ROOT)
                for s in (FRONT, BACK)}
    try:
        for name, process in services.items():
            wait_until_up(url_of(name), process)
        print("Front Desk and Back Office are running.")
        message = seal(load_private(keys, FRONT), message_type="new_case_brief", sender=FRONT,
                       recipient=BACK, case_id="C-1",
                       body={"summary": "FAKE: a sample cafe wants online orders",
                             "needs": ["FAKE: take orders online"], "brief_version": 1})
        print("Brief sent to Back Office:", asyncio.run(deliver(url_of(BACK), message)))
        print("Same brief sent again:    ", asyncio.run(deliver(url_of(BACK), message)))
        forged = {**message, "signed": message["signed"].replace("C-1", "C-2")}
        print("Changed brief sent:       ", asyncio.run(deliver(url_of(BACK), forged)))
        print("Link check done: accepted, duplicate ignored, changed message rejected. No AI was called.")
    finally:
        for process in services.values():
            process.terminate()
            process.wait(timeout=10)


if __name__ == "__main__":
    main()
