"""Carries signed messages with the official A2A library, on this computer only."""

import uuid

import httpx
from a2a.client import ClientConfig, create_client
from a2a.helpers import get_data_parts, new_data_message
from a2a.server.agent_execution import AgentExecutor
from a2a.server.request_handlers import DefaultRequestHandler
from a2a.server.routes import create_agent_card_routes, create_jsonrpc_routes
from a2a.server.tasks import InMemoryTaskStore
from a2a.types import AgentCapabilities, AgentCard, AgentInterface, AgentSkill, Role, SendMessageRequest
from starlette.applications import Starlette
from starlette.middleware import Middleware
from starlette.middleware.trustedhost import TrustedHostMiddleware
from starlette.responses import PlainTextResponse

from shared.a2a.envelope import MAX_SIZE
from shared.a2a.messages import VERSION, Rejected

HOST = "127.0.0.1"


def agent_card(name: str, url: str) -> AgentCard:
    return AgentCard(
        name=name, description=f"{name} service (local only)", version=VERSION,
        supported_interfaces=[AgentInterface(url=url, protocol_binding="JSONRPC",
                                             protocol_version="1.0")],
        capabilities=AgentCapabilities(streaming=False),
        skills=[AgentSkill(id="signed-messages", name="Signed messages",
                           description="Accepts the fixed, signed message types only",
                           tags=["local"])],
        default_input_modes=["application/json"], default_output_modes=["application/json"])


class SizeLimit:
    """Refuses oversized requests before they reach the app."""

    def __init__(self, app, limit: int = MAX_SIZE * 2):
        self.app, self.limit = app, limit

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http":
            return await self.app(scope, receive, send)
        body, more = b"", True
        while more:
            event = await receive()
            if event["type"] == "http.disconnect":
                return
            body += event.get("body", b"")
            more = event.get("more_body", False)
            if len(body) > self.limit:
                return await PlainTextResponse("too large", status_code=413)(scope, receive, send)
        replayed = False

        async def replay():
            nonlocal replayed
            if replayed:
                return await receive()
            replayed = True
            return {"type": "http.request", "body": body, "more_body": False}

        await self.app(scope, replay, send)


IN_FLIGHT: set[str] = set()  # message ids being worked on now; the retry loop skips them


class Receiver(AgentExecutor):
    def __init__(self, inbox, on_accepted, control):
        self.inbox, self.on_accepted, self.control = inbox, on_accepted, control
        self.tasks: set = set()

    async def _handle(self, content):
        IN_FLIGHT.add(content["id"])
        try:
            await self.on_accepted(content)
            self.inbox.done(content["id"])
        except Exception as error:  # the message stays 'new' in the queue
            self.inbox.audit.append(self.inbox.me, "a2a.handle", "failed",
                                    case_id=content["case_id"],
                                    details={"error": type(error).__name__})
        finally:
            IN_FLIGHT.discard(content["id"])

    async def execute(self, context, event_queue):
        parts = get_data_parts(context.message.parts)
        try:
            if len(context.message.parts) != 1 or len(parts) != 1:
                raise Rejected("not a signed message")
            result, content = self.inbox.receive(parts[0])
        except Rejected:
            # the sender is not told why; the reason is in the audit log
            result, content = "rejected", None
        if content is not None and content["type"] == "stop_case":
            self.control.stop_case(content["case_id"], content["body"]["reason"])
            self.inbox.done(content["id"])
        elif content is not None and self.control.stopped(content["case_id"]):
            # kept in the queue, so nothing is lost, but nothing runs
            self.inbox.audit.append(self.inbox.me, "a2a.handle", "held: stopped",
                                    case_id=content["case_id"])
        elif content is not None and self.on_accepted is not None:
            # Answer "accepted" at once. Slow AI work runs in the background.
            import asyncio
            task = asyncio.ensure_future(self._handle(content))
            self.tasks.add(task)
            task.add_done_callback(self.tasks.discard)
        await event_queue.enqueue_event(new_data_message({"result": result}, role=Role.ROLE_AGENT))

    async def cancel(self, context, event_queue):
        raise NotImplementedError("messages cannot be cancelled")


def build_app(name: str, url: str, inbox, control, on_accepted=None) -> Starlette:
    card = agent_card(name, url)
    handler = DefaultRequestHandler(Receiver(inbox, on_accepted, control), InMemoryTaskStore(), card)
    return Starlette(
        routes=[*create_agent_card_routes(card), *create_jsonrpc_routes(handler, "/")],
        middleware=[Middleware(TrustedHostMiddleware, allowed_hosts=[HOST, "localhost"]),
                    Middleware(SizeLimit)])


async def deliver(url: str, wire: dict, http: httpx.AsyncClient | None = None) -> str:
    """Send one signed message. Returns accepted, duplicate, or rejected."""
    own = http is None
    # trust_env=False: local traffic must never go through a proxy
    http = http or httpx.AsyncClient(timeout=10, trust_env=False)
    try:
        client = await create_client(agent_card("peer", url),
                                     ClientConfig(streaming=False, httpx_client=http))
        request = SendMessageRequest(message=new_data_message(wire, role=Role.ROLE_USER))
        request.message.message_id = uuid.uuid4().hex
        async for reply in client.send_message(request):
            if reply.HasField("message"):
                return get_data_parts(reply.message.parts)[0]["result"]
        raise RuntimeError("the other service sent no reply")
    finally:
        if own:
            await http.aclose()
