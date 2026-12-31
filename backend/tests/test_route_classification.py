"""E0 R4: every route is public, staff or owner. A new route without an
audience fails here."""
import pytest
from fastapi.routing import APIRoute, APIWebSocketRoute

from app.main import app
from app.security.deps import require_owner, require_staff

PUBLIC_PREFIX = "/api/v1/public/"
OPEN = {"/health"}
SELF_CHECKED_WS = {"/api/v1/scan-intake/ws/{session_id}"}  # checks the staff cookie itself


def _calls(dependant):
    for d in dependant.dependencies:
        yield d.call
        yield from _calls(d)


def audience(route) -> str:
    calls = set(_calls(route.dependant))
    if require_owner in calls:
        return "owner"
    if require_staff in calls:
        return "staff"
    if route.path in OPEN or route.path.startswith(PUBLIC_PREFIX):
        return "public"
    if route.path in SELF_CHECKED_WS:
        return "staff-ws"
    return "UNCLASSIFIED"


ROUTES = [r for r in app.routes if isinstance(r, (APIRoute, APIWebSocketRoute))]


def test_every_route_has_an_audience():
    bad = [f"{sorted(getattr(r, 'methods', None) or ['WS'])} {r.path}" for r in ROUTES if audience(r) == "UNCLASSIFIED"]
    assert bad == []


def test_public_prefix_has_no_staff_routes_and_admin_prefix_is_owner():
    for r in ROUTES:
        if r.path.startswith("/api/v1/admin/"):
            assert audience(r) == "owner", r.path
        if r.path.startswith(PUBLIC_PREFIX):
            assert audience(r) == "public", r.path


SAMPLE_STAFF = [("GET", "/api/v1/skus"), ("GET", "/api/v1/sales"), ("POST", "/api/v1/skus"),
                ("GET", "/api/v1/dashboard"), ("GET", "/api/v1/orders"), ("GET", "/api/v1/jobs")]
SAMPLE_OWNER = [("GET", "/api/v1/admin/settings"), ("GET", "/api/v1/admin/games"), ("GET", "/api/v1/admin/staff-users"),
                ("POST", "/api/v1/sync/cards?game_id=mtg"), ("POST", "/api/v1/jobs/scryfall_sync/run")]


@pytest.mark.parametrize("method,path", SAMPLE_STAFF + SAMPLE_OWNER)
async def test_anonymous_and_customer_get_401(anon, method, path):
    assert (await anon.request(method, path)).status_code == 401
    reg = await anon.post("/api/v1/public/auth/register", json={"name": "C", "email": "c@x.mx", "password": "clave-larga-123", "accept_terms": True})
    hdr = {"Authorization": f"Bearer {reg.json()['token']}"}
    assert (await anon.request(method, path, headers=hdr)).status_code == 401


@pytest.mark.parametrize("method,path", SAMPLE_OWNER)
async def test_employee_gets_403_on_owner_routes(anon, db, method, path):
    from app.services import accounts
    await accounts.create_staff(db, "E", "e@s7.mx", "employee", password="clave-larga-123")
    await db.commit()
    tok = (await anon.post("/api/v1/public/auth/login", json={"email": "e@s7.mx", "password": "clave-larga-123", "accept_terms": True})).json()["token"]
    assert (await anon.request(method, path, headers={"Authorization": f"Bearer {tok}"})).status_code == 403


async def test_public_routes_work_anonymously(anon):
    for path in ("/health", "/api/v1/public/shop/home", "/api/v1/public/catalog/games",
                 "/api/v1/public/catalog/search?q=bolt"):
        assert (await anon.get(path)).status_code == 200, path


async def test_session_cookie_authenticates_and_logout_clears_it(anon, db):
    from app.services import accounts
    await accounts.create_staff(db, "E", "e@s7.mx", "employee", password="clave-larga-123")
    await db.commit()
    r = await anon.post("/api/v1/public/auth/login", json={"email": "e@s7.mx", "password": "clave-larga-123", "accept_terms": True})
    cookie = r.headers["set-cookie"].lower()
    assert "httponly" in cookie and "samesite=strict" in cookie
    assert (await anon.get("/api/v1/skus")).status_code == 200   # cookie only, no header
    await anon.post("/api/v1/public/auth/logout")
    assert (await anon.get("/api/v1/skus")).status_code == 401


async def test_login_rate_limit(anon, db):
    from app.services import accounts
    await accounts.create_staff(db, "E", "e@s7.mx", "employee", password="clave-larga-123")
    await db.commit()
    for _ in range(5):
        assert (await anon.post("/api/v1/public/auth/login", json={"email": "e@s7.mx", "password": "mala-mala-mala"})).status_code == 401
    r = await anon.post("/api/v1/public/auth/login", json={"email": "e@s7.mx", "password": "clave-larga-123", "accept_terms": True})
    assert r.status_code == 429 and int(r.headers["retry-after"]) > 0


async def test_customer_sees_only_own_orders(anon, client):
    s = (await client.post("/api/v1/skus", json={"category_id": "sealed", "name": "Box", "shelf_price_cents": 1000,
                                                  "quantity": 3})).json()
    await client.patch(f"/api/v1/skus/{s['id']}", json={"available_online": True, "online_quantity": 3})
    from datetime import date, timedelta
    tomorrow = (date.today() + timedelta(days=1)).isoformat()
    toks = []
    for email in ("a@x.mx", "b@x.mx"):
        r = await anon.post("/api/v1/public/auth/register", json={"name": "X", "email": email, "password": "clave-larga-123", "accept_terms": True})
        toks.append({"Authorization": f"Bearer {r.json()['token']}"})
    order = (await anon.post("/api/v1/public/orders", headers=toks[0],
                             json={"items": [{"sku_id": s["id"]}], "pickup_date": tomorrow})).json()
    assert (await anon.get(f"/api/v1/public/orders/{order['id']}", headers=toks[0])).status_code == 200
    assert (await anon.get(f"/api/v1/public/orders/{order['id']}", headers=toks[1])).status_code == 404
    assert (await anon.get("/api/v1/public/orders", headers=toks[1])).json() == []


async def test_cookie_secure_only_over_https(anon, db):
    from app.services import accounts
    await accounts.create_staff(db, "E", "e@s7.mx", "employee", password="clave-larga-123")
    await db.commit()
    body = {"email": "e@s7.mx", "password": "clave-larga-123"}
    plain = (await anon.post("/api/v1/public/auth/login", json=body)).headers["set-cookie"].lower()
    tunnel = (await anon.post("/api/v1/public/auth/login", json=body,
                              headers={"X-Forwarded-Proto": "https"})).headers["set-cookie"].lower()
    assert "secure" not in plain and "secure" in tunnel
