"""Settings come from environment variables, then the local .env file."""

import os
from dataclasses import dataclass
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
ENVIRONMENTS = ("dev", "test", "demo")
LLM_MODES = ("replay",)  # live modes are added with the LLM swap layer


@dataclass(frozen=True)
class Settings:
    app_env: str
    llm_mode: str


def read_env_file(path: Path) -> dict[str, str]:
    if not path.exists():
        return {}
    values = {}
    for line in path.read_text(encoding="utf-8-sig").splitlines():
        line = line.strip()
        if line and not line.startswith("#") and "=" in line:
            key, value = line.split("=", 1)
            values[key.strip()] = value.strip()
    return values


def load_settings(env_file: Path = ROOT / ".env", environ=os.environ) -> Settings:
    values = {**read_env_file(env_file), **environ}
    app_env = values.get("APP_ENV", "dev")
    llm_mode = values.get("LLM_MODE", "replay")
    if app_env not in ENVIRONMENTS:
        raise ValueError(f"APP_ENV must be one of {ENVIRONMENTS}")
    if llm_mode not in LLM_MODES:
        raise ValueError(f"LLM_MODE must be one of {LLM_MODES}")
    return Settings(app_env, llm_mode)
