"""Free tests: a changed document voids approval; client codes work once."""

import re
from datetime import datetime, timezone
from email import message_from_bytes, policy
from types import SimpleNamespace

import pytest

from services.front_desk.client_approval import ClientApprovals
from services.front_desk.coordinator import Coordinator
from services.front_desk.discovery_case import CaseFile
from services.front_desk.intake import intake_config
from services.front_desk.intake.pipeline import Intake, Outcome
from shared.approval_queue import ApprovalQueue, bundle
from shared.audit import AuditLog
from shared.auth import Denied, rules
from shared.auth.agents import AgentAuth
from shared.auth.approvals import Approvals, Target, content_hash
from shared.auth.secrets_tools import totp_code
from shared.auth.staff import StaffAuth, create_encryption_key
from shared.clock import FakeClock
from shared.control import Control
from shared.database import connect, create_database
from tests.services.test_discovery import ITEMS, FakeLLM, fact, reply
from tests.services.test_intake import make

PASSWORD = "fake-test-password-1"  # pragma: allowlist secret
OFFER = "Subject: Our offer [C-1]\nHello,\nPlease read the attached offer.\n"


@pytest.fixture
def world(tmp_path):
    create_database(tmp_path / "main.db")
    create_encryption_key(tmp_path / "field.key")
    # a Monday morning in Pakistan
    clock = FakeClock(datetime(2026, 11, 30, 6, 0, tzinfo=timezone.utc))
    audit = AuditLog.create(tmp_path / "audit.db", tmp_path / "audit.key", clock)
    auth = StaffAuth(tmp_path / "main.db", tmp_path / "field.key", audit, clock)
    secrets = {n: auth.bootstrap_owner(n, PASSWORD) for n in ("owner_a", "owner_b")}
    with connect(auth.db_path) as db:       # one account for every other role
        for role in rules()["roles"][1:]:
            secrets[role] = auth._insert(db, role, PASSWORD, [role])
    intake = Intake(tmp_path / "main.db", tmp_path / "field.key", audit, intake_config(), clock)
    queue = ApprovalQueue(Approvals(auth), intake.box)
    client = ClientApprovals(queue, intake, tmp_path / "outbox")
    intake.process(make(message_id="<start@fake.test>"))
    thread = [("In-Reply-To", "<start@fake.test>")]
    intake.process(make("I agree", headers=thread))

    def login(name="owner_a"):
        clock.advance(seconds=30)
        return auth.login(name, PASSWORD,
                          totp_code(secrets[name], int(clock.now().timestamp()) // 30))

    def approve(number, name="owner_a"):
        session = login(name)
        shown = queue.view(session, number)
        clock.advance(seconds=60)
        return queue.decide(session, number, shown["content_hash"], True)

    pdf = tmp_path / "offer.pdf"
    pdf.write_bytes(b"%PDF- fake offer version one")

    def send_offer(text=OFFER):
        price_n, price = queue.add("approve_price", "C-1", "price", f"quote for {text}",
                                   {"estimator"})
        number, target = queue.add("approve_outgoing", "C-1", "offer", bundle(text, (pdf,)),
                                   {"proposal_writer"})
        path = client.send_offer(approve(price_n), price, approve(number), target, text, (pdf,))
        return target, path

    def code_from_mail():
        mail = max((tmp_path / "outbox").glob("C-1-code-*.eml"),
                   key=lambda p: int(p.stem.rsplit("-", 1)[1]))
        body = message_from_bytes(mail.read_bytes(), policy=policy.default).get_content()
        return re.search(r"OK-[A-Z0-9]{8}", body).group(0)

    def client_says(words):
        outcome = intake.process(make(words, headers=thread))
        return client.confirm(outcome, words)

    return SimpleNamespace(path=tmp_path, clock=clock, audit=audit, auth=auth, intake=intake,
                           queue=queue, client=client, login=login, approve=approve, pdf=pdf,
                           send_offer=send_offer, code=code_from_mail, says=client_says,
                           thread=thread)


def test_offer_goes_out_with_pdf_and_a_code_that_works_once(world):
    _, path = world.send_offer()
    sent = message_from_bytes(path.read_bytes(), policy=policy.default)
    assert [a.get_filename() for a in sent.iter_attachments()] == ["offer.pdf"]
    code = world.code()
    assert world.says(f"Yes please. {code}") == "approved"
    assert world.client.is_approved("C-1", "offer")
    assert "no open code" in world.says(f"{code} again")
    assert code.encode() not in world.queue.db_path.read_bytes()
    assert world.audit.verify() == []


def test_code_expires_after_15_minutes_and_a_new_one_replaces_it(world):
    target, _ = world.send_offer()
    old = world.code()
    world.clock.advance(minutes=15)
    assert "expired" in world.says(old)
    world.client.send_code(target)
    assert "wrong code" == world.says(old + " second try")
    assert world.says(world.code()) == "approved"


def test_only_three_codes_per_offer(world):
    target, _ = world.send_offer()
    world.client.send_code(target)
    world.client.send_code(target)
    with pytest.raises(Denied, match="too many"):
        world.client.send_code(target)


def test_five_wrong_codes_lock_it(world):
    world.send_offer()
    right = world.code()
    for _ in range(5):
        assert world.client.confirm(Outcome("ready", "C-1"), "OK-AAAAAAAA") == "wrong code"
    assert "no open code" in world.client.confirm(Outcome("ready", "C-1"), right)


def test_a_changed_document_voids_the_client_code_and_approval(world):
    world.send_offer()
    code = world.code()
    world.queue.add("approve_outgoing", "C-1", "offer", "a changed offer", {"proposal_writer"})
    assert "void" in world.says(code)
    assert not world.client.is_approved("C-1", "offer")


def test_approval_is_lost_when_the_offer_changes_later(world):
    world.send_offer()
    assert world.says(world.code()) == "approved"
    world.queue.add("approve_outgoing", "C-1", "offer", "version two", {"proposal_writer"})
    assert not world.client.is_approved("C-1", "offer")


def test_a_changed_file_or_text_cannot_be_sent(world):
    price_n, price = world.queue.add("approve_price", "C-1", "price", "q", {"estimator"})
    number, target = world.queue.add("approve_outgoing", "C-1", "offer",
                                     bundle(OFFER, (world.pdf,)), {"proposal_writer"})
    tokens = world.approve(price_n), world.approve(number)
    world.pdf.write_bytes(b"%PDF- swapped after approval")
    with pytest.raises(Denied, match="not the approved"):
        world.client.send_offer(tokens[0], price, tokens[1], target, OFFER, (world.pdf,))
    assert not list((world.path / "outbox").glob("*.eml"))


def test_an_offer_cannot_go_out_without_the_price_approval(world):
    number, target = world.queue.add("approve_outgoing", "C-1", "offer",
                                     bundle(OFFER, (world.pdf,)), {"proposal_writer"})
    token = world.approve(number)
    with pytest.raises(Denied):
        world.client.send_offer("made-up", target, token, target, OFFER, (world.pdf,))
    fake_price = Target("approve_price", "C-1", "price", 1, content_hash("q"))
    with pytest.raises(Denied):
        world.client.send_offer("made-up", fake_price, token, target, OFFER, (world.pdf,))


def test_strangers_and_bad_emails_cannot_use_a_code(world):
    world.send_offer()
    code = world.code()
    stranger = world.intake.process(make(code, sender="x@other.test", headers=world.thread))
    assert "may not" in world.client.confirm(stranger, code)
    unverified = world.intake.process(make(code + " ok", headers=world.thread, verified=False))
    assert "may not" in world.client.confirm(unverified, code)
    assert "no open code" in world.client.confirm(Outcome("ready", "C-2"), code)
    assert world.says(code + " yes") == "approved"
    assert world.says("Thank you") is None


def test_stop_blocks_the_code(world):
    world.send_offer()
    Control(world.queue.db_path).stop_case("C-1", "test")
    assert world.client.confirm(Outcome("ready", "C-1"), world.code()) == "stopped"


def test_queue_shows_reasons_differences_and_urgent_first(world):
    world.queue.add("approve_srs", "C-1", "srs", "line one\nold", {"srs_writer"})
    number, _ = world.queue.add("approve_outgoing", "C-1", "note", "hello", {"demo_guide"},
                                ("risk flag: budget",))
    second, _ = world.queue.add("approve_srs", "C-1", "srs", "line one\nnew", {"srs_writer"})
    waiting = world.queue.waiting()
    assert [w["id"] for w in waiting] == [number, second]  # old SRS version is void
    assert waiting[0]["reasons"] == ["risk flag: budget"] and "owner" in waiting[0]["roles"]
    shown = world.queue.view(world.login("owner_a"), number)
    assert shown["content"] == "hello"
    # an Owner may not approve an SRS (spec 3.4)
    with pytest.raises(Denied):
        world.queue.view(world.login("owner_b"), second)


def test_differences_from_the_last_version_are_shown(world):
    world.queue.add("approve_outgoing", "C-1", "note", "line one\nold", {"demo_guide"})
    number, _ = world.queue.add("approve_outgoing", "C-1", "note", "line one\nnew",
                                {"demo_guide"})
    changes = world.queue.view(world.login(), number)["changes"]
    assert "-old" in changes and "+new" in changes


def test_must_read_first_reject_needs_reason_and_fast_approvals_are_checked(world):
    number, target = world.queue.add("approve_outgoing", "C-1", "note", "hi", {"demo_guide"})
    session = world.login()
    with pytest.raises(Denied, match="read it"):
        world.queue.decide(session, number, target.content_hash, True)
    world.queue.view(session, number)
    with pytest.raises(Denied, match="reason"):
        world.queue.decide(session, number, target.content_hash, False)
    assert world.queue.decide(session, number, target.content_hash, True)  # at once
    assert world.queue.spot_checks() == [(number, 0.0)]


def test_reminder_then_owner_and_never_an_automatic_approval(world):
    number, _ = world.queue.add("approve_outgoing", "C-1", "note", "hi", {"demo_guide"})
    assert world.queue.check_timeouts() == []
    world.clock.advance(hours=24)
    assert world.queue.check_timeouts() == [("remind", number)]
    assert world.queue.check_timeouts() == []
    world.clock.advance(hours=24)
    assert world.queue.check_timeouts() == [("escalate_to_owner", number)]
    world.clock.advance(days=30)
    assert world.queue.check_timeouts() == []
    assert [w["id"] for w in world.queue.waiting()] == [number]


def test_no_reminders_outside_working_hours(world):
    world.queue.add("approve_outgoing", "C-1", "note", "hi", {"demo_guide"})
    world.clock.advance(days=5, hours=12)  # Saturday evening
    assert world.queue.check_timeouts() == []


def test_consent_notice_and_summary_confirmation(world):
    cases = CaseFile(world.queue.db_path, world.path / "field.key", world.audit, world.clock)
    guard = {"summary": "A cafe.", "is_inquiry": True, "is_english": True, "suspicious": False,
             "reason": "none"}
    coordinator = Coordinator(
        world.intake, cases, AgentAuth(world.queue.approvals, world.audit),
        FakeLLM(guard), FakeLLM(reply([fact(i) for i in ITEMS],
                                      ["users", "must_have", "goal"]), reply()),
        world.queue)
    number, target = coordinator.queue_consent("C-1")
    assert "I agree" in world.queue.content(number)
    assert coordinator.handle("C-1").status == "asking"
    # a second pass with nothing left to ask gives the summary
    world.intake.process(make("Customers and staff use it.", headers=world.thread))
    coordinator.small_llm.replies.append(guard)
    assert coordinator.handle("C-1").status == "summary"
    yes = "Yes, that is right"
    # before the summary has really been sent, "yes" confirms nothing
    assert not coordinator.confirm_summary("C-1", yes)
    summary = next(w for w in world.queue.waiting() if w["item"] == "discovery_summary")
    token = world.approve(summary["id"])
    coordinator.send_draft(summary["id"], token, world.path / "outbox")
    assert not coordinator.confirm_summary("C-1", "No, that is not right")
    assert coordinator.confirm_summary("C-1", yes)
    assert cases.state("C-1")["status"] == "confirmed"


def test_an_expired_code_in_a_reply_brings_a_new_code(world):
    world.send_offer()
    old = world.code()
    world.clock.advance(minutes=15)
    result = world.says(old)
    assert "expired" in result and "a new code was sent" in result
    new = world.code()
    assert new != old
    assert world.says(new) == "approved"


def test_a_plain_request_for_a_new_code_gets_one(world):
    world.send_offer()
    old = world.code()
    assert "a new code was sent" in world.says("Please send me a new code")
    new = world.code()
    assert new != old
    assert world.says(old + " third try") == "wrong code"  # the old one was replaced
    assert world.says(new) == "approved"


def test_new_code_requests_stop_at_the_cap_of_three(world):
    world.send_offer()
    assert "a new code was sent" in world.says("Please send a new code")
    assert "a new code was sent" in world.says("Please send another code")
    out = world.says("Please send a new code again")
    assert "no new code sent" in out and "too many" in out


def test_a_locked_code_is_not_replaced_by_a_mail(world):
    world.send_offer()
    mails = lambda: len(list((world.path / "outbox").glob("C-1-code-*.eml")))
    for i in range(5):
        assert world.client.confirm(Outcome("ready", "C-1"), "OK-AAAAAAAA") == "wrong code"
    before = mails()
    assert "locked" in world.client.confirm(Outcome("ready", "C-1"), "Please send a new code")
    assert mails() == before
