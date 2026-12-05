"""Put one test client's first email into the fake inbox as an .eml file.
Without --yes it only prints the plan. It never calls the AI and never reads the key.
Usage: python scripts/write_client_mail.py E01 [--yes]
"""

import json
import sys
from email.message import EmailMessage
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from services.front_desk.intake import intake_config  # noqa: E402
from shared.database import data_dir  # noqa: E402
from shared.settings import load_settings  # noqa: E402


def main() -> None:
    ids = [a for a in sys.argv[1:] if not a.startswith("--")]
    if len(ids) != 1:
        raise SystemExit("Give one client id, for example E01.")
    client = json.loads((ROOT / "tests" / "clients" / f"{ids[0]}.json").read_text(encoding="utf-8"))
    config = intake_config()
    settings = load_settings()
    inbox = data_dir(settings.app_env) / "mail" / "inbox"
    sender, domain = client["email"], client["email"].split("@")[-1]
    message = EmailMessage()
    message["Authentication-Results"] = f"{config['agency']['auth_server']}; dmarc=pass header.from={domain}"
    message["From"], message["To"], message["Subject"] = sender, config["agency"]["address"], "Inquiry"
    message["Message-ID"] = f"<{client['id'].lower()}-first@fake.test>"
    message.set_content(client["first_email"])
    target = inbox / f"{client['id']}_first.eml"
    print(f"Client {client['id']} ({client['type']}), mode {settings.llm_mode}, env {settings.app_env}")
    print(f"Would write: {target}")
    if "--yes" not in sys.argv:
        print("Nothing written. Add --yes to write the file. No AI is called either way.")
        return
    inbox.mkdir(parents=True, exist_ok=True)
    target.write_bytes(message.as_bytes())
    print("Written. Start the Front Desk to read it.")


if __name__ == "__main__":
    main()