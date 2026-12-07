"""Start-up shared by both services."""

import asyncio

import uvicorn

from shared.a2a.inbox import Inbox
from shared.a2a.messages import BACK, FRONT
from shared.a2a.signing import load_private, load_publics
from shared.a2a.transport import HOST, build_app
from shared.audit import AuditLog
from shared.control import Control
from shared.database import data_dir
from shared.settings import load_settings

PORTS = {FRONT: 8701, BACK: 8702}


def url_of(service: str) -> str:
    return f"http://{HOST}:{PORTS[service]}/"


def serve(me: str, make_handler, background=None) -> None:
    """background(private_key, folder, audit): the service's own work loop, if any."""
    folder = data_dir(load_settings().app_env)
    audit = AuditLog(folder / "audit.db", folder / "audit.key")
    inbox = Inbox(me, folder / f"{me}.db", load_publics(folder / "keys"), audit)
    private_key = load_private(folder / "keys", me)  # a service loads only its own
    app = build_app(me, url_of(me), inbox, Control(folder / "main.db"),
                    make_handler(private_key))
    server = uvicorn.Server(uvicorn.Config(app, host=HOST, port=PORTS[me], log_level="warning"))
    if background is None:
        server.run()
        return

    async def both() -> None:
        task = asyncio.create_task(background(private_key, folder, audit))
        try:
            await server.serve()
        finally:
            task.cancel()

    asyncio.run(both())
