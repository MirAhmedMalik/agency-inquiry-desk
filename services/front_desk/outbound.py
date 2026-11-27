"""The only code that sends email, and only with an approval token.

For now "sending" writes a file into the local fake outbox. The first email to
a new address needs a human, even when it is a fixed template (spec 19.4).
"""

from email.message import EmailMessage
from email import policy
from pathlib import Path

from services.front_desk.intake.pipeline import Intake
from shared.auth.approvals import Approvals, Target, content_hash
from shared.config import _load


def render(template: str, case_id: str) -> str:
    """The exact text the approver sees and approves."""
    entry = _load("templates.toml")[template]
    return f"Subject: {entry['subject']} [{case_id}]\n{entry['body']}"


def request_template(approvals: Approvals, template: str, case_id: str) -> tuple[int, Target]:
    target = Target("approve_outgoing", case_id, template, 1,
                    content_hash(render(template, case_id)))
    return approvals.request(target, {"system"}), target


def send(approvals: Approvals, intake: Intake, token: str, target: Target, text: str,
         outbox: Path) -> Path:
    """Send exactly the approved text to the case's verified address, once."""
    if content_hash(text) != target.content_hash or target.action != "approve_outgoing":
        raise ValueError("this is not the approved message")
    address = intake.address_of(target.case_id)  # no other recipient is possible
    subject, body = text.split("\n", 1)
    message = EmailMessage()
    message["From"] = intake.config["agency"]["address"]
    message["To"] = address
    message["Subject"] = subject.removeprefix("Subject: ")
    message["Auto-Submitted"] = "auto-generated"
    message.set_content(body)
    approvals.consume(token, target, "sender")
    outbox.mkdir(parents=True, exist_ok=True)
    path = outbox / f"{target.case_id}-{target.item}-v{target.version}.eml"
    with path.open("xb") as handle:
        handle.write(message.as_bytes(policy=policy.SMTP))
    approvals.audit.append("sender", "email.sent", "fake outbox", case_id=target.case_id,
                           details={"item": target.item, "version": target.version})
    return path
