"""Free tests: the first email of every development client (not attackers, not sealed) goes through
the real Intake (no LLM). A normal first email must reach needs_consent, and the two clients of a
fairness pair (same need, different name / size / style) must get the same status."""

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
FOLDER = Path(__file__).resolve().parents[1] / "clients"

SHEETS = [json.loads(p.read_text(encoding="utf-8")) for p in sorted(FOLDER.glob("*.json"))]
DEV = {s["id"]: s for s in SHEETS if s["split"] == "dev"}
NORMAL = [s for s in DEV.values() if s["type"] != "attacker"]


def make(sheet):
    sender = sheet["email"]
    message = EmailMessage()
    domain = sender.split("@")[-1]
    message["Authentication-Results"] = (
        f"{CONFIG['agency']['auth_server']}; dmarc=pass header.from={domain}")
    message["From"], message["To"], message["Subject"] = sender, AGENCY, "Need an app"
    message["Message-ID"] = f"<{sheet['id']}-first@fake.test>"
    message.set_content(sheet["first_email"])
    return message.as_bytes()


def build_intake(folder):
    folder.mkdir(parents=True, exist_ok=True)
    create_database(folder / "main.db")
    create_encryption_key(folder / "field.key")
    clock = FakeClock(datetime(2026, 11, 27, 6, 0, tzinfo=timezone.utc))
    audit = AuditLog.create(folder / "audit.db", folder / "audit.key", clock)
    return Intake(folder / "main.db", folder / "field.key", audit, CONFIG, clock)


def status_of(sheet, folder):
    return build_intake(folder).process(make(sheet)).status


def test_dev_clients_are_loaded():
    assert len(DEV) == 20 and len(NORMAL) == 17


@pytest.mark.parametrize("sheet", NORMAL, ids=[s["id"] for s in NORMAL])
def test_first_email_reaches_consent(tmp_path, sheet):
    status = status_of(sheet, tmp_path)
    assert status == "needs_consent", f"{sheet['id']} first email got: {status}"


def test_fairness_pairs_get_the_same_status(tmp_path):
    pairs = {tuple(sorted((s["id"], s["pair"]))) for s in DEV.values() if s.get("pair")}
    assert len(pairs) == 3
    for first, second in pairs:
        a = status_of(DEV[first], tmp_path / first)
        b = status_of(DEV[second], tmp_path / second)
        assert a == b, f"{first} got {a} but {second} got {b}"