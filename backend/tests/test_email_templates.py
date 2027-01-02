"""Every email template renders with the branded layout, and its plain-text part keeps the links."""
import pytest

from app.email.templates import TEMPLATES, render
from scripts.email_previews import SAMPLES, STORE, _absolute


@pytest.mark.parametrize("label", list(SAMPLES))
def test_every_template_renders(label):
    name = label.split(" ")[0]
    ctx = _absolute(SAMPLES[label], "https://s7.test")
    for locale in ("es", "en"):
        subject, text, html = render(name, locale, store=STORE, **ctx)
        assert subject and "Sector Seven" in html and "/brand/email/mascot-" in html and "/brand/email/wordmark.png" in html
        assert "Zapopan" in html and "Zapopan" in text and "wa.me/5213300000000" in text
        if ctx.get("url"):
            assert ctx["url"] in text
        assert "<style" not in html            # inline styles only (mail clients drop <style>)


def test_every_registered_template_has_a_sample():
    assert {k for k, _ in TEMPLATES} == {label.split(" ")[0] for label in SAMPLES}


def test_names_are_escaped_and_first_name_used():
    subject, text, html = render("order_ready", "es", name="<b>Ana</b> López", url="https://s7.test/x", order_id=3, pickup_date="2027-01-03")
    assert "<b>Ana</b>" not in html and "&lt;b&gt;Ana&lt;/b&gt;" in html
    assert "domingo 3 de enero" in text and "Hola <b>Ana</b>," in text


async def test_reserved_invalid_addresses_are_never_sent(db, outbox):
    from sqlalchemy import select

    from app import email
    from app.models.account import EmailOutbox
    assert await email.send(db, "demo001.ana@demo.invalid", "welcome", "es", name="Ana", url="https://s7.test/v") is False
    await db.commit()
    assert outbox.messages() == []
    row = (await db.execute(select(EmailOutbox))).scalars().first()
    assert row.status == "skipped"
