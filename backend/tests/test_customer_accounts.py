"""Owner list of registered (online) customer accounts on /usuarios."""
PW = "una-clave-segura"


async def _register(client, name, email):
    r = await client.post("/api/v1/public/auth/register",
                          json={"name": name, "email": email, "password": PW, "accept_terms": True}, headers={"Authorization": ""})
    assert r.status_code == 201
    return r.json()["token"]


async def test_lists_only_customers_with_a_login(client):
    await _register(client, "Ana", "ana@x.mx")
    await client.post("/api/v1/customers", json={"name": "Solo caja", "email": "caja@x.mx"})  # no password yet
    await client.post("/api/v1/public/auth/login", json={"email": "ana@x.mx", "password": PW})
    data = (await client.get("/api/v1/admin/customer-accounts")).json()
    assert [r["email"] for r in data["rows"]] == ["ana@x.mx"]
    row = data["rows"][0]
    assert row["providers"] == ["password"] and row["last_login_at"] and row["is_active"]
    assert data["total"] == 1
    assert (await client.get("/api/v1/admin/customer-accounts", params={"q": "zzz"})).json()["rows"] == []
    assert (await client.get("/api/v1/admin/customer-accounts", params={"q": "AN"})).json()["total"] == 1


async def test_deactivate_signs_customer_out(client):
    token = await _register(client, "Ana", "ana@x.mx")
    cid = (await client.get("/api/v1/admin/customer-accounts")).json()["rows"][0]["id"]
    me = {"Authorization": f"Bearer {token}"}
    assert (await client.get("/api/v1/public/auth/me", headers=me)).status_code == 200
    r = await client.patch(f"/api/v1/admin/customer-accounts/{cid}", json={"is_active": False})
    assert r.status_code == 200 and r.json()["is_active"] is False
    assert (await client.get("/api/v1/public/auth/me", headers=me)).status_code == 401
    assert (await client.post("/api/v1/public/auth/login", json={"email": "ana@x.mx", "password": PW})).status_code == 401
    assert (await client.patch(f"/api/v1/admin/customer-accounts/{cid}", json={"is_active": True})).json()["is_active"]


async def test_customer_accounts_owner_only(anon, client):
    token = await _register(client, "Ana", "ana@x.mx")
    assert (await anon.get("/api/v1/admin/customer-accounts")).status_code == 401
    assert (await anon.get("/api/v1/admin/customer-accounts", headers={"Authorization": f"Bearer {token}"})).status_code == 401


def _verify_token(outbox, to):
    import re
    for msg in reversed(outbox.messages()):
        if msg["To"] == to:
            m = re.search(r"/verificar/([A-Za-z0-9_\-]+)", msg.get_body(("plain",)).get_content())
            if m:
                return m.group(1)
    raise AssertionError("no verification link")


async def test_welcome_email_link_verifies_email(client, outbox):
    await _register(client, "Ana", "ana@x.mx")
    token = _verify_token(outbox, "ana@x.mx")
    r = await client.post("/api/v1/public/auth/verify-email", json={"token": token})
    assert r.status_code == 200 and r.json()["name"] == "Ana"
    assert (await client.get("/api/v1/admin/customer-accounts")).json()["rows"][0]["email_verified"] is True
    assert (await client.post("/api/v1/public/auth/verify-email", json={"token": token})).status_code == 400  # single use


async def test_owner_resends_verification(client, outbox):
    await _register(client, "Ana", "ana@x.mx")
    first = _verify_token(outbox, "ana@x.mx")
    cid = (await client.get("/api/v1/admin/customer-accounts")).json()["rows"][0]["id"]
    r = await client.post(f"/api/v1/admin/customer-accounts/{cid}/send-verification")
    assert r.status_code == 200 and outbox.messages()[-1]["X-Template"] == "verify_email"
    second = _verify_token(outbox, "ana@x.mx")
    assert first != second
    assert (await client.post("/api/v1/public/auth/verify-email", json={"token": first})).status_code == 400  # replaced
    assert (await client.post("/api/v1/public/auth/verify-email", json={"token": second})).status_code == 200
    assert (await client.post(f"/api/v1/admin/customer-accounts/{cid}/send-verification")).status_code == 409


async def test_verify_and_password_links_dont_cross(client, outbox):
    await _register(client, "Ana", "ana@x.mx")
    verify = _verify_token(outbox, "ana@x.mx")
    await client.post("/api/v1/public/auth/request-reset", json={"email": "ana@x.mx"})
    reset = outbox.last_link("ana@x.mx")
    # a verify link can't set a password, a reset link can't verify, and asking for one doesn't cancel the other
    assert (await client.post("/api/v1/public/auth/set-password", json={"token": verify, "password": PW + "x"})).status_code == 400
    assert (await client.post("/api/v1/public/auth/verify-email", json={"token": reset})).status_code == 400
    assert (await client.post("/api/v1/public/auth/verify-email", json={"token": verify})).status_code == 200
