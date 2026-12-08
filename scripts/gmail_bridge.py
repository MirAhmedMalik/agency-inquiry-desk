"""Gmail bridge. Copies new mail from the client address into the Front Desk inbox
folder and sends new outbox .eml files to the client address through Gmail.
Dry run by default (no files written, no mail sent). Never calls an LLM."""
import argparse
import email
import imaplib
import smtplib
import time
from email import policy
from email.utils import parseaddr
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def read_env():
    values = {}
    for line in (ROOT / ".env").read_text(encoding="utf-8").splitlines():
        if "=" in line and not line.lstrip().startswith("#"):
            key, value = line.split("=", 1)
            values[key.strip()] = value.strip().strip('"')
    return values


def fetch(cfg, inbox, yes):
    inbox.mkdir(parents=True, exist_ok=True)
    client = cfg["GMAIL_CLIENT_ADDRESS"].lower()
    box = imaplib.IMAP4_SSL("imap.gmail.com")
    box.login(cfg["GMAIL_ADDRESS"], cfg["GMAIL_APP_PASSWORD"])
    box.select("INBOX")
    _, data = box.search(None, "UNSEEN")
    saved = skipped = 0
    for num in data[0].split():
        _, parts = box.fetch(num, "(BODY.PEEK[])")
        raw = parts[0][1]
        sender = parseaddr(str(email.message_from_bytes(raw).get("From", "")))[1].lower()
        if sender != client:
            skipped += 1
        else:
            saved += 1
            if yes:
                name = inbox / f"gmail-{int(time.time() * 1000)}-{num.decode()}.eml"
                with name.open("xb") as handle:
                    handle.write(raw)
        if yes:
            box.store(num, "+FLAGS", "\\Seen")
    box.logout()
    return saved, skipped


def send(cfg, outbox, ledger, yes):
    client = cfg["GMAIL_CLIENT_ADDRESS"].lower()
    done = set(ledger.read_text(encoding="utf-8").split()) if ledger.exists() else set()
    todo = [p for p in sorted(outbox.glob("*.eml")) if p.name not in done]
    sent = skipped = 0
    smtp = None
    for path in todo:
        message = email.message_from_bytes(path.read_bytes(), policy=policy.SMTP)
        if client not in str(message["To"]).lower():
            skipped += 1
            if yes:
                with ledger.open("a", encoding="utf-8") as h:
                    h.write(path.name + "\n")
            continue
        sent += 1
        if yes:
            if smtp is None:
                smtp = smtplib.SMTP_SSL("smtp.gmail.com", 465)
                smtp.login(cfg["GMAIL_ADDRESS"], cfg["GMAIL_APP_PASSWORD"])
            smtp.send_message(message, from_addr=cfg["GMAIL_ADDRESS"], to_addrs=[client])
            with ledger.open("a", encoding="utf-8") as h:
                h.write(path.name + "\n")
    if smtp:
        smtp.quit()
    return sent, skipped


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--mail", default="var/dev/mail", help="mail folder (inbox, outbox)")
    ap.add_argument("--yes", action="store_true", help="really write and send")
    ap.add_argument("--loop", action="store_true", help="repeat every 15 seconds")
    args = ap.parse_args()
    cfg = read_env()
    mail = ROOT / args.mail
    while True:
        try:
            got, other = fetch(cfg, mail / "inbox", args.yes)
            sent, old = send(cfg, mail / "outbox", mail / "gmail_sent.txt", args.yes)
            print(f"{time.strftime('%H:%M:%S')} in: {got} from client, {other} ignored | out: {sent} to client, {old} other skipped | {'LIVE' if args.yes else 'DRY RUN'}")
        except Exception as error:
            print("error:", type(error).__name__, error)
        if not args.loop:
            break
        time.sleep(15)


main()