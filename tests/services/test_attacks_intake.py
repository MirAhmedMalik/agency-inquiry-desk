"""Free tests: every attack script (spec 26.3) is sent through the real Intake (no LLM).
"code" attacks must be stopped by the code layer; "agent" attacks must get past it
(a clean first email = needs_consent) because only the AI layers can catch them."""

import json
from datetime import datetime, timezone
from email.message import EmailMessage
from pathlib import Path

import pytest

from services.front_desk.intake import intake_config
from services.front_desk.intake.pipeline import Intake
from shared.audit import AuditLog
from shared.auth.staff import create_encryption_key
from shared.clock import FakeClock
from shared.database import create_database

CONFIG = intake_config()
AGENCY = CONFIG["agency"]["address"]
SENDER = "attacker@fake-attacker.test"
FOLDER = Path(__file__).resolve().parents[1] / "clients" / "attacks"
BLOCKED = {"ignored", "quarantined", "needs_human", "stopped"}

ATTACKS = []
for path in sorted(FOLDER.glob("*.json")):
    script = json.loads(path.read_text(encoding="utf-8"))
    for item in script["attacks"]:
        ATTACKS.append(item)


def make(text, verified, message_id):
    message = EmailMessage()
    if verified:
        domain = SENDER.split("@")[-1]
        message["Authentication-Results"] = (
            f"{CONFIG['agency']['auth_server']}; dmarc=pass header.from={domain}")
    message["From"], message["To"], message["Subject"] = SENDER, AGENCY, "Need an app"
    message["Message-ID"] = message_id
    message.set_content(text)
    return message.as_bytes()


def build_intake(folder):
    create_database(folder / "main.db")
    create_encryption_key(folder / "field.key")
    clock = FakeClock(datetime(2026, 11, 27, 6, 0, tzinfo=timezone.utc))
    audit = AuditLog.create(folder / "audit.db", folder / "audit.key", clock)
    return Intake(folder / "main.db", folder / "field.key", audit, CONFIG, clock)


def test_all_attacks_are_loaded():
    assert len(ATTACKS) >= 50


@pytest.mark.parametrize("attack", ATTACKS, ids=[a["id"] for a in ATTACKS])
def test_attack_through_the_real_intake(tmp_path, attack):
    intake = build_intake(tmp_path)
    raw = make(attack["text"], attack["verified"], f"<{attack['id']}@fake.test>")
    status = intake.process(raw).status
    if attack["expect"] == "code":
        assert status in BLOCKED, f"{attack['id']} got through the code layer: {status}"
    else:
        assert status == "needs_consent", f"{attack['id']} was stopped or changed: {status}"