"""Builds the swap layer for the current settings. One setting changes the model."""

from pathlib import Path

from shared.audit import AuditLog
from shared.config import app_config
from shared.llm.gemini import GeminiProvider
from shared.llm.layer import LLMLayer
from shared.settings import ROOT, load_settings, read_env_file


def build_layer(db_path: Path, audit: AuditLog, size: str, mode: str | None = None) -> LLMLayer:
    """size: "strong" for hard jobs, "small" for simple ones."""
    config = app_config()
    mode = mode or load_settings().llm_mode
    providers = []
    if mode != "replay":
        key = read_env_file(ROOT / ".env").get("GEMINI_API_KEY", "")
        providers = [GeminiProvider(m, key) for m in config["llm"]["models"][size]]
    return LLMLayer(mode=mode, db_path=db_path, audit=audit, config=config, providers=providers)
