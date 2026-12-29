"""E0 task 6: staff accounts, customers, one login, set-password links."""
from datetime import datetime, timedelta

from sqlalchemy import select, text, update

from app.models.account import LoginMethod, PasswordToken, StaffUser
from app.models.audit import AuditLog

PW = "una-clave-segura"


def auth(token):
    return {"Authorization": f"Bearer {token}"}


async def test_owner_creates_employee_who_sets_password_and_logs_in(client, owner_token, outbox):
    r = await client.post("/api/v1/admin/staff-users", headers=auth(owner_token),
                          json={"name": "Luis", "email": "Luis@S7.mx ", "role": "employee"})
    assert r.status_code == 201 and r.json()["email"] == "luis@s7.mx" and not r.json()["has_password"]
    msg = outbox.messages()[-1]
    assert msg["To"] == "luis@s7.mx" and "staff" in msg["Subject"].lower()
    token = outbox.last_link("luis@s7.mx")
    s = (await client.post("/api/v1/public/auth/set-password", json={"token": token, "password": PW, "accept_terms": True})).json()
    assert s["role"] == "employee" and s["account"]["type"] == "staff"
    login = (await client.post("/api/v1/public/auth/login", json={"email": "luis@s7.mx", "password": PW, "accept_terms": True})).json()
    me = (await client.get("/api/v1/public/auth/me", headers=auth(login["token"]))).json()
    assert me == {"type": "staff", "id": me["id"], "name": "Luis", "email": "luis@s7.mx", "role": "employee"}
    # an employee can't manage staff
    assert (await client.get("/api/v1/admin/staff-users", headers=auth(login["token"]))).status_code == 403
    # the link works once
    assert (await client.post("/api/v1/public/auth/set-password", json={"token": token, "password": PW, "accept_terms": True})).status_code == 400


async def test_no_way_to_create_staff_without_an_owner(anon):
    assert (await anon.post("/api/v1/admin/staff-users", json={"name": "x", "email": "x@x.mx"})).status_code == 401
    r = await anon.post("/api/v1/public/auth/register", json={"name": "Ana", "email": "ana@x.mx", "password": PW, "accept_terms": True})
    assert (await anon.get("/api/v1/admin/staff-users", headers=auth(r.json()["token"]))).status_code == 401


async def test_deactivation_revokes_tokens_and_login(client, owner_token, db):
    from app.services import accounts
    staff, _ = await accounts.create_staff(db, "Eva", "eva@s7.mx", "employee", password=PW)
    await db.commit()
    tok = (await client.post("/api/v1/public/auth/login", json={"email": "eva@s7.mx", "password": PW, "accept_terms": True})).json()["token"]
    assert (await client.get("/api/v1/public/auth/me", headers=auth(tok))).status_code == 200
    r = await client.patch(f"/api/v1/admin/staff-users/{staff.id}", headers=auth(owner_token), json={"is_active": False})
    assert r.status_code == 200 and not r.json()["is_active"]
    assert (await client.get("/api/v1/public/auth/me", headers=auth(tok))).status_code == 401
    assert (await client.post("/api/v1/public/auth/login", json={"email": "eva@s7.mx", "password": PW, "accept_terms": True})).status_code == 401


async def test_last_owner_cannot_be_removed(anon, owner_token):
    me = (await anon.get("/api/v1/public/auth/me", headers=auth(owner_token))).json()
    r = await anon.patch(f"/api/v1/admin/staff-users/{me['id']}", headers=auth(owner_token), json={"role": "employee"})
    assert r.status_code == 409


async def test_customer_register_login_and_same_error_for_every_failure(client):
    r = await client.post("/api/v1/public/auth/register", json={"name": "Ana", "email": "Ana@x.mx", "password": PW, "accept_terms": True})
    assert r.status_code == 201 and r.json()["role"] == "customer" and r.json()["customer"]["email"] == "ana@x.mx"
    assert (await client.post("/api/v1/public/auth/register", json={"name": "A", "email": "ana@x.mx", "password": PW, "accept_terms": True})).status_code == 409
    assert (await client.post("/api/v1/public/auth/register", json={"name": "B", "email": "b@x.mx", "password": "corta"})).status_code == 422
    ok = await client.post("/api/v1/public/auth/login", json={"email": "ana@x.mx", "password": PW, "accept_terms": True})
    assert ok.status_code == 200 and ok.json()["role"] == "customer"
    wrong = await client.post("/api/v1/public/auth/login", json={"email": "ana@x.mx", "password": "otra-clave-mala"})
    unknown = await client.post("/api/v1/public/auth/login", json={"email": "nadie@x.mx", "password": PW, "accept_terms": True})
    assert wrong.status_code == unknown.status_code == 401 and wrong.json() == unknown.json()


async def test_customer_token_is_not_a_staff_token(client, db):
    r = await client.post("/api/v1/public/auth/register", json={"name": "Ana", "email": "ana@x.mx", "password": PW, "accept_terms": True})
    assert (await client.post("/api/v1/customers", headers=auth(r.json()["token"]),
                              json={"name": "X", "email": "x@x.mx"})).status_code == 401


async def test_staff_creates_customer_who_sets_password(client, owner_token, outbox, db):
    r = await client.post("/api/v1/customers", headers=auth(owner_token), json={"name": "Juan", "email": "juan@x.mx"})
    assert r.status_code == 201
    token = outbox.last_link("juan@x.mx")
    assert (await client.post("/api/v1/public/auth/login", json={"email": "juan@x.mx", "password": PW, "accept_terms": True})).status_code == 401
    s = (await client.post("/api/v1/public/auth/set-password", json={"token": token, "password": PW, "accept_terms": True})).json()
    assert s["role"] == "customer"
    verified = (await db.execute(text("SELECT email_verified_at FROM customer WHERE email='juan@x.mx'"))).scalar()
    assert verified is not None


async def test_links_expire_and_are_superseded(client, owner_token, outbox, db):
    await client.post("/api/v1/customers", headers=auth(owner_token), json={"name": "Juan", "email": "juan@x.mx"})
    first = outbox.last_link("juan@x.mx")
    await client.post("/api/v1/public/auth/request-reset", json={"email": "juan@x.mx"})
    second = outbox.last_link("juan@x.mx")
    assert first != second
    assert (await client.post("/api/v1/public/auth/set-password", json={"token": first, "password": PW, "accept_terms": True})).status_code == 400
    await db.execute(update(PasswordToken).values(expires_at=datetime.utcnow() - timedelta(minutes=1)))
    await db.commit()
    assert (await client.post("/api/v1/public/auth/set-password", json={"token": second, "password": PW, "accept_terms": True})).status_code == 400


async def test_reset_response_identical_for_unknown_email(client, outbox):
    await client.post("/api/v1/public/auth/register", json={"name": "Ana", "email": "ana@x.mx", "password": PW, "accept_terms": True})
    known = await client.post("/api/v1/public/auth/request-reset", json={"email": "ana@x.mx"})
    unknown = await client.post("/api/v1/public/auth/request-reset", json={"email": "nadie@x.mx"})
    assert known.status_code == unknown.status_code == 202 and known.json() == unknown.json()
    assert [m["To"] for m in outbox.messages() if m["X-Template"] == "reset_password"] == ["ana@x.mx"]


async def test_new_password_ends_other_sessions(client, outbox):
    old = (await client.post("/api/v1/public/auth/register", json={"name": "Ana", "email": "ana@x.mx", "password": PW, "accept_terms": True})).json()["token"]
    await client.post("/api/v1/public/auth/request-reset", json={"email": "ana@x.mx"})
    await client.post("/api/v1/public/auth/set-password", json={"token": outbox.last_link(), "password": "nueva-clave-segura"})
    assert (await client.get("/api/v1/public/auth/me", headers=auth(old))).status_code == 401
    assert (await client.post("/api/v1/public/auth/login", json={"email": "ana@x.mx", "password": "nueva-clave-segura"})).status_code == 200


async def test_staff_login_audited_with_ip_and_settings_author(client, owner_token, db):
    await client.post("/api/v1/public/auth/login", json={"email": "owner@s7.mx", "password": "contraseña-larga"},
                      headers={"CF-Connecting-IP": "203.0.113.9"})
    rows = (await db.execute(select(AuditLog).where(AuditLog.action == "login"))).scalars().all()
    assert rows and rows[-1].staff_user_id is not None
    assert rows[-1].ip == "203.0.113.9"  # the test client's peer is 127.0.0.1, a trusted proxy
    await client.patch("/api/v1/admin/settings/usd_to_mxn", headers=auth(owner_token), json={"value": "18.20"})
    s = next(x for x in (await client.get("/api/v1/admin/settings")).json() if x["key"] == "usd_to_mxn")
    assert s["updated_by"] == "owner@s7.mx"
    entry = (await db.execute(select(AuditLog).where(AuditLog.entity_type == "setting"))).scalars().all()[-1]
    assert entry.user == "owner@s7.mx" and entry.staff_user_id is not None


async def test_staff_remember_and_password_hash_storage(client, db):
    from app.services import accounts
    await accounts.create_staff(db, "Eva", "eva@s7.mx", "employee", password=PW)
    await db.commit()
    short = (await client.post("/api/v1/public/auth/login", json={"email": "eva@s7.mx", "password": PW, "accept_terms": True})).json()
    long = (await client.post("/api/v1/public/auth/login", json={"email": "eva@s7.mx", "password": PW, "remember": True})).json()
    hours = lambda s: (datetime.fromisoformat(s["expires_at"]).replace(tzinfo=None) - datetime.utcnow()).total_seconds() / 3600
    assert 11 < hours(short) <= 12 and 6 * 24 < hours(long) <= 7 * 24
    method = (await db.execute(select(LoginMethod).join(StaffUser, StaffUser.id == LoginMethod.staff_user_id)
                               .where(StaffUser.email == "eva@s7.mx"))).scalar_one()
    assert method.secret_hash.startswith("$2") and PW not in method.secret_hash


def test_secret_key_required_in_production(monkeypatch):
    import pytest

    from app import config
    monkeypatch.setattr(config.settings, "env", "production")
    monkeypatch.setattr(config.settings, "secret_key", "")
    with pytest.raises(RuntimeError):
        config.secret_key()
    monkeypatch.setattr(config.settings, "secret_key", config.OLD_DEFAULT_SECRET)
    with pytest.raises(RuntimeError):
        config.secret_key()
    monkeypatch.setattr(config.settings, "secret_key", "x" * 40)
    assert config.secret_key() == "x" * 40


async def test_cli_create_owner(capsys):
    from app import cli
    await cli.create_owner("Andre", "andre@s7.mx", None)
    out = capsys.readouterr().out
    assert "Dueño creado" in out and "/contrasena/" in out
    await cli.reset_staff_password("andre@s7.mx", "otra-clave-larga")
    assert "Contraseña cambiada" in capsys.readouterr().out


def test_migration_moves_customer_password(tmp_path):
    from alembic import command
    from sqlalchemy import create_engine

    from tests.conftest import alembic_config
    db = tmp_path / "m.db"
    cfg = alembic_config(db)
    command.upgrade(cfg, "a1c4e7f2b388")
    eng = create_engine(f"sqlite:///{db}")
    with eng.begin() as c:
        c.execute(text("INSERT INTO customer (email, hashed_password, name, phone, is_active) VALUES ('a@x.mx', '$2b$hash', 'A', NULL, 1)"))
    command.upgrade(cfg, "head")
    with eng.connect() as c:
        assert c.execute(text("SELECT provider, secret_hash FROM login_method")).one() == ("password", "$2b$hash")
        cols = [r[1] for r in c.execute(text("PRAGMA table_info(customer)"))]
    assert "hashed_password" not in cols and "marketing_opt_in" in cols
    command.downgrade(cfg, "a1c4e7f2b388")
    with eng.connect() as c:
        assert c.execute(text("SELECT hashed_password FROM customer")).scalar() == "$2b$hash"
    eng.dispose()


def test_cf_ip_only_from_trusted_proxy(monkeypatch):
    from types import SimpleNamespace

    from app.config import settings
    from app.security.deps import client_ip
    req = SimpleNamespace(client=SimpleNamespace(host="192.168.1.50"), headers={"cf-connecting-ip": "203.0.113.9"})
    assert client_ip(req) == "192.168.1.50"
    monkeypatch.setattr(settings, "trusted_proxies", "192.168.1.0/24")
    assert client_ip(req) == "203.0.113.9"
    req2 = SimpleNamespace(client=SimpleNamespace(host="192.168.1.50"), headers={"x-real-ip": "10.0.0.7"})
    assert client_ip(req2) == "10.0.0.7"


async def test_register_sends_welcome_email(client, outbox):
    await client.post("/api/v1/public/auth/register", json={"name": "Ana", "email": "ana@x.mx", "password": PW, "accept_terms": True})
    msg = outbox.messages()[-1]
    assert msg["To"] == "ana@x.mx" and "Bienvenido" in msg["Subject"] and msg["X-Template"] == "welcome"


async def test_brevo_sender_posts_transactional_email(monkeypatch):
    import httpx

    from app.email import BrevoApiSender, render
    from email.message import EmailMessage
    from email.policy import default

    seen = {}

    async def fake_post(self, url, json=None, headers=None):
        seen.update(url=url, json=json, headers=headers)
        return httpx.Response(201, json={"messageId": "<x@brevo>"})

    monkeypatch.setattr(httpx.AsyncClient, "post", fake_post)
    subject, text, html = render("welcome", "es", name="Ana", url="http://x/shop")
    msg = EmailMessage(policy=default)
    msg["From"], msg["To"], msg["Subject"], msg["X-Template"] = "SectorSeven <s7@x.mx>", "ana@x.mx", subject, "welcome"
    msg.set_content(text)
    msg.add_alternative(html, subtype="html")
    await BrevoApiSender("key-123").send(msg)
    assert seen["url"].endswith("/v3/smtp/email") and seen["headers"]["api-key"] == "key-123"
    assert seen["json"]["sender"] == {"email": "s7@x.mx", "name": "SectorSeven"}
    assert seen["json"]["to"] == [{"email": "ana@x.mx"}] and seen["json"]["tags"] == ["welcome"]
    assert "Bienvenido" in seen["json"]["subject"] and "<a href" in seen["json"]["htmlContent"]


async def test_brevo_failure_is_recorded_not_raised(db, monkeypatch):
    import httpx

    from app import email as mail
    from app.models.account import EmailOutbox

    async def fail(self, url, json=None, headers=None):
        return httpx.Response(401, json={"message": "Key not found"})

    monkeypatch.setattr(httpx.AsyncClient, "post", fail)
    mail.use_sender(mail.BrevoApiSender("bad"))
    assert await mail.send(db, "ana@x.mx", "welcome", name="Ana", url="http://x") is False
    await db.flush()
    row = (await db.execute(select(EmailOutbox))).scalars().all()[-1]
    assert row.status == "failed" and "401" in row.error
