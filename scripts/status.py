"""What `run` shows until the services are built."""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from shared.settings import load_settings  # noqa: E402

settings = load_settings()
if settings.app_env != "demo":
    print("=" * 40 + "\n   TEST MODE - fake data only\n" + "=" * 40)
print(f"Environment: {settings.app_env} | LLM mode: {settings.llm_mode}")
print("The services are not built yet (see docs/STEP_LOG.md).")
