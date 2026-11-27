"""Plain-code handling of incoming email. No AI in this folder."""

from shared.config import _load


def intake_config() -> dict:
    return _load("intake.toml")
