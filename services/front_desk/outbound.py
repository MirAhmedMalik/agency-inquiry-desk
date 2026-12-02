"""The only code that sends email. For now "sending" writes a file into the local
fake outbox. The one recipient is always the case's verified address.

send() needs an approval token. deliver() is used by send() and for the fixed
approval-code message that follows an approved offer.
"""

from email import policy
from email.message import EmailMessage
from pathlib import Path

from services.front_desk.intake.pipeline import Intake
from shared.approval_queue import bundle
from shared.auth.approvals import Approvals, Target, content_hash
from services.front_desk.sent_log import note_sent
from shared.config import _load


def render(template: str, case_id: str) -> str:
    """The exact text the approver sees and approves."""
    entry = _load("templates.toml")[template]
    return f"Subject: {entry['subject']} [{case_id}]\n{entry['body']}"


def request_template(approvals: Approvals, template: str, case_id: str) -> tuple[int, Target]:
    target = Target("approve_outgoing", case_id, template, 1,
                    content_hash(render(template, case_id)))
    return approvals.request(target, {"system"}), target


def deliver(intake: Intake, case_id: str, text: str, outbox: Path, name: str,
            attachments: tuple[Path, ...] = ()) -> Path:
    address = intake.address_of(case_id)  # no other recipient is possible
    subject, body = text.split("\n", 1)
    message = EmailMessage()
    message["From"] = intake.config["agency"]["address"]
    message["To"] = address
    message["Subject"] = subject.removeprefix("Subject: ")
    message["Auto-Submitted"] = "auto-generated"
    message.set_content(body)
    for path in attachments:
        message.add_attachment(path.read_bytes(), maintype="application", subtype="pdf",
                               filename=path.name)
    outbox.mkdir(parents=True, exist_ok=True)
    target_file = outbox / f"{name}.eml"
    with target_file.open("xb") as handle:  # never overwrites: sent once
        handle.write(message.as_bytes(policy=policy.SMTP))
    return target_file


def send(approvals: Approvals, intake: Intake, token: str, target: Target, text: str,
         outbox: Path, attachments: tuple[Path, ...] = ()) -> Path:
    """Send exactly the approved text and files, once."""
    if content_hash(bundle(text, attachments)) != target.content_hash \
            or target.action != "approve_outgoing":
        raise ValueError("this is not the approved message")
    intake.address_of(target.case_id)  # fail before the token is used up
    approvals.consume(token, target, "sender")
    path = deliver(intake, target.case_id, text, outbox,
                   f"{target.case_id}-{target.item}-v{target.version}", attachments)
    note_sent(approvals.db_path, target.case_id, target.item, approvals.clock.now().isoformat())
    approvals.audit.append("sender", "email.sent", "fake outbox", case_id=target.case_id,
                           details={"item": target.item, "version": target.version})
    return path
