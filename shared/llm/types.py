"""Shapes passed through the swap layer, and its errors."""

from dataclasses import dataclass
from typing import Protocol


@dataclass(frozen=True)
class LLMRequest:
    agent: str
    prompt_name: str           # file prompts/<name>.v<version>.txt
    prompt_version: int
    client_text: str           # data only; never mixed into our instructions
    reply_form: dict[str, type]  # required field name -> type
    case_id: str | None = None
    max_output_tokens: int = 1000
    temperature: float = 0.1


@dataclass(frozen=True)
class ProviderReply:
    text: str
    input_tokens: int
    output_tokens: int


class Provider(Protocol):
    name: str
    model: str
    usd_per_million_input: float
    usd_per_million_output: float

    def complete(self, instructions: str, client_text: str, *,
                 max_output_tokens: int, temperature: float) -> ProviderReply: ...


class ProviderError(Exception):
    """The provider failed or refused (network, rate limit, server error)."""


class CapReached(Exception):
    """The call was blocked because it could pass a cost cap."""


class BadReply(Exception):
    """The reply had the wrong form twice. A human must look."""


class LLMPaused(Exception):
    """No provider is available. Work pauses and staff are told."""


class MissingRecording(Exception):
    """Replay mode has no saved answer for this request."""
