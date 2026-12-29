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
