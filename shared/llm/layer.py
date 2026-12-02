"""Model choice, cost caps, fixed reply form, cache, fallback, replay, logging."""

import hashlib
import json
from datetime import timedelta
from pathlib import Path

from shared.audit import AuditLog
from shared.clock import Clock
from shared.control import Control
from shared.database import connect
from shared.llm.costs import CostLedger, estimate_tokens, price
from shared.llm.types import (
    BadReply, LLMPaused, LLMRequest, MissingRecording, Provider, ProviderError,
)
from shared.settings import ROOT


def _digest(*parts) -> str:
    return hashlib.sha256(json.dumps(parts, ensure_ascii=False).encode("utf-8")).hexdigest()


def check_form(text: str, form: dict[str, type]) -> dict | None:
    """The reply must be a JSON object with exactly these fields and types."""
    try:
        data = json.loads(text)
    except ValueError:
        return None
    if not isinstance(data, dict) or set(data) != set(form):
        return None
    # exact type, so that true/false is not accepted as a number
    ok = all(type(data[k]) is t or (t is float and type(data[k]) is int) for k, t in form.items())
    return data if ok else None


class LLMLayer:
    def __init__(self, *, mode: str, db_path: Path, audit: AuditLog, config: dict,
                 providers: list[Provider] = (), clock: Clock | None = None,
                 prompts_dir: Path = ROOT / "prompts",
                 recordings_dir: Path = ROOT / "data" / "recordings"):
        """providers are in fallback order: free ones first, the paid one last."""
        if mode not in ("replay", "live", "record"):
            raise ValueError("unknown LLM mode")
        self.mode = mode
        self.db_path, self.audit = db_path, audit
        self.providers = list(providers)
        self.clock = clock or Clock()
        self.limits = config["llm"]["limits"]
        self.ledger = CostLedger(db_path, config["llm"]["caps_usd"], self.clock)
        self.prompts_dir, self.recordings_dir = prompts_dir, recordings_dir
        self._resting: dict[str, object] = {}  # provider name -> time it may be tried again

    def complete(self, request: LLMRequest) -> dict:
        Control(self.db_path).check(request.case_id, request.agent)
        prompt_file = self.prompts_dir / f"{request.prompt_name}.v{request.prompt_version}.txt"
        instructions = prompt_file.read_text(encoding="utf-8")
        form = {k: t.__name__ for k, t in sorted(request.reply_form.items())}
        # Editing a prompt changes the key, so an old answer is never reused.
        key = _digest(request.prompt_name, request.prompt_version, instructions,
                      request.client_text, form, request.max_output_tokens, request.temperature)
        if self.mode == "replay":
            return self._replay(request, key)

        saved = self._cached(key)
        if saved is not None and (data := check_form(saved, request.reply_form)) is not None:
            self._log(request, "llm.cache", "ok", request_key=key[:16])
            return data

        for attempt in (1, 2):
            text = self._call(request, instructions)
            data = check_form(text, request.reply_form)
            if data is not None:
                with connect(self.db_path) as db:
                    db.execute("INSERT OR REPLACE INTO llm_cache VALUES (?,?,?)",
                               (key, text, self.clock.now().isoformat()))
                if self.mode == "record":
                    self._record(request, key, text)
                return data
            self._log(request, "llm.reply_form", "wrong", attempt=attempt)
        raise BadReply(f"{request.agent}: wrong reply form twice; send to a human")

    def _replay(self, request: LLMRequest, key: str) -> dict:
        path = self.recordings_dir / f"{key}.json"
        if not path.exists():
            self._log(request, "llm.replay", "missing", request_key=key[:16])
            raise MissingRecording(f"no saved answer for {request.agent} ({path.name})")
        data = check_form(json.loads(path.read_text(encoding="utf-8"))["reply"], request.reply_form)
        if data is None:
            self._log(request, "llm.replay", "wrong form", request_key=key[:16])
            raise BadReply(f"saved answer {path.name} has the wrong form")
        self._log(request, "llm.replay", "ok", request_key=key[:16])
        return data

    def _call(self, request: LLMRequest, instructions: str) -> str:
        max_out = min(request.max_output_tokens, self.limits["max_output_tokens"])
        input_estimate = estimate_tokens(instructions + request.client_text)
        for provider in self.providers:
            Control(self.db_path).check(request.case_id, request.agent)
            until = self._resting.get(provider.name)
            if until is not None and self.clock.now() < until:
                continue
            estimate = price(input_estimate, max_out, provider)
            try:
                row, warnings = self.ledger.reserve(request, provider, estimate)
            except Exception as error:
                self._log(request, "llm.cap", "blocked", provider=provider.name, reason=str(error))
                raise
            for cap in warnings:
                self._log(request, "llm.cap", "warning", cap=cap)
            try:
                reply = provider.complete(instructions, request.client_text,
                                          max_output_tokens=max_out, temperature=request.temperature)
            except ProviderError as error:
                # The estimate stays booked: a failed call may still be billed.
                self._resting[provider.name] = self.clock.now() + timedelta(
                    seconds=self.limits["cooldown_seconds"])
                self._log(request, "llm.call", "provider error", provider=provider,
                          reason=str(error)[:80])
                continue
            cost = price(reply.input_tokens, reply.output_tokens, provider)
            self.ledger.settle(row, cost)
            self._log(request, "llm.call", "ok", provider=provider, usd=round(cost, 6))
            return reply.text
        self._log(request, "llm.paused", "alert staff")
        raise LLMPaused("no LLM provider is available")

    def _cached(self, key: str) -> str | None:
        with connect(self.db_path) as db:
            row = db.execute("SELECT reply FROM llm_cache WHERE key = ?", (key,)).fetchone()
        return row[0] if row else None

    def _record(self, request: LLMRequest, key: str, text: str) -> None:
        # Recordings go into the repo, so only fake data may ever be recorded.
        self.recordings_dir.mkdir(parents=True, exist_ok=True)
        content = {"agent": request.agent, "prompt": request.prompt_name, "reply": text}
        (self.recordings_dir / f"{key}.json").write_text(
            json.dumps(content, indent=2, ensure_ascii=False), encoding="utf-8")

    def _log(self, request: LLMRequest, action: str, result: str, provider=None, **details) -> None:
        versions = {"prompt": f"{request.prompt_name}.v{request.prompt_version}"}
        if isinstance(provider, str):
            details["provider"] = provider
        elif provider is not None:
            versions.update(provider=provider.name, model=provider.model)
        self.audit.append(request.agent, action, result, case_id=request.case_id,
                          details=details, versions=versions)
