"""Email sending behind one interface (E0 R8).

`send()` renders a template for a locale, hands it to the configured sender
("file" writes .eml files to data/outbox for development and tests; "smtp"
sends through a relay such as Brevo) and records the attempt in
`email_outbox`. Links with tokens are only in the message, never in the outbox
table.
"""
from __future__ import annotations

import asyncio
import smtplib
import ssl
from datetime import datetime
from email.message import EmailMessage
from email.policy import default as _policy
from email.utils import make_msgid
from pathlib import Path
from typing import Protocol

from sqlalchemy.ext.asyncio import AsyncSession

from app.config import settings
from app.email.templates import render
from app.models.account import EmailOutbox


class EmailSender(Protocol):
    async def send(self, message: EmailMessage) -> None: ...


class FileSender:
    def __init__(self, folder: Path):
        self.folder = folder

    async def send(self, message: EmailMessage) -> None:
        self.folder.mkdir(parents=True, exist_ok=True)
        stamp = datetime.utcnow().strftime("%Y%m%dT%H%M%S%f")
        to = message["To"].replace("@", "_at_").replace(" ", "")
        (self.folder / f"{stamp}-{to}.eml").write_bytes(bytes(message))


class BrevoApiSender:
    """Brevo transactional email over its HTTP API (POST /v3/smtp/email).
    The sender address must be verified in Brevo."""

    URL = "https://api.brevo.com/v3/smtp/email"

    def __init__(self, api_key: str):
        self.api_key = api_key

    async def send(self, message: EmailMessage) -> None:
        import httpx
        from email.utils import getaddresses, parseaddr

        name, addr = parseaddr(message["From"])
        to = [{"email": a, **({"name": n} if n else {})} for n, a in getaddresses([message["To"]])]
        html = message.get_body(("html",))
        text = message.get_body(("plain",))
        payload = {"sender": {"email": addr, **({"name": name} if name else {})}, "to": to,
                   "subject": message["Subject"],
                   "htmlContent": html.get_content() if html else None,
                   "textContent": text.get_content() if text else None,
                   "tags": [message["X-Template"]] if message["X-Template"] else None}
        payload = {k: v for k, v in payload.items() if v is not None}
        async with httpx.AsyncClient(timeout=20) as client:
            r = await client.post(self.URL, json=payload, headers={"api-key": self.api_key, "accept": "application/json"})
        if r.status_code >= 300:
            raise RuntimeError(f"Brevo {r.status_code}: {r.text[:300]}")


class SmtpSender:
    def __init__(self, host: str, port: int, user: str, password: str):
        self.host, self.port, self.user, self.password = host, port, user, password

    def _send_sync(self, message: EmailMessage) -> None:
        with smtplib.SMTP(self.host, self.port, timeout=30) as smtp:
            smtp.starttls(context=ssl.create_default_context())
            if self.user:
                smtp.login(self.user, self.password)
            smtp.send_message(message)

    async def send(self, message: EmailMessage) -> None:
        await asyncio.to_thread(self._send_sync, message)


_override: EmailSender | None = None


def use_sender(sender: EmailSender | None) -> None:
    """Tests point this at a FileSender in a temp folder."""
    global _override
    _override = sender


def outbox_dir() -> Path:
    return settings.data_dir / "outbox"


def sender() -> EmailSender:
    if _override is not None:
        return _override
    if settings.email_backend == "brevo":
        if not settings.brevo_api_key:
            raise RuntimeError("TCG_EMAIL_BACKEND=brevo needs TCG_BREVO_API_KEY")
        return BrevoApiSender(settings.brevo_api_key)
    if settings.email_backend == "smtp":
        return SmtpSender(settings.smtp_host, settings.smtp_port, settings.smtp_user, settings.smtp_password)
    return FileSender(outbox_dir())


async def send(db: AsyncSession, to: str, template: str, locale: str = "es", **context) -> bool:
    """Send one email. Never raises on delivery failure: the failure is recorded
    in the outbox and False is returned, so a broken mail server can't break a
    sale or an account creation. Caller commits."""
    if to.strip().lower().endswith(".invalid"):
        # RFC 2606 reserved domain: the demo data's customers (scripts/demo_data.py) never get real mail
        db.add(EmailOutbox(to_address=to, template=template, locale=locale, status="skipped", error="reserved .invalid address"))
        return False
    from app.email.templates import store_info
    try:
        store = await store_info(db)
    except Exception:  # noqa: BLE001 - the footer contacts are optional; never block an email on them
        store = {}
    subject, text, html = render(template, locale, store=store, **context)
    msg = EmailMessage(policy=_policy)
    msg["From"] = settings.email_from
    msg["To"] = to
    msg["Subject"] = subject
    msg["Message-ID"] = make_msgid(domain="sectorseven.mx")
    msg["X-Template"] = template
    msg.set_content(text)
    msg.add_alternative(html, subtype="html")
    row = EmailOutbox(to_address=to, template=template, locale=locale, status="sent")
    try:
        await sender().send(msg)  # sender() itself may raise on bad config: recorded, not raised
        row.sent_at = datetime.utcnow()
    except Exception as exc:  # noqa: BLE001 - any delivery error is recorded, not raised
        row.status = "failed"
        row.error = f"{type(exc).__name__}: {exc}"[:500]
    db.add(row)
    return row.status == "sent"
