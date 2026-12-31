"""E12 task 1: «Voy a ir» (counts only)."""
from datetime import timedelta

from app.store_time import today

PW = "una-clave-segura"


async def _customer(anon, email):
    r = await anon.post("/api/v1/public/auth/register", json={"name": "Ana", "email": email, "password": PW, "accept_terms": True})
    anon.cookies.clear()
    return {"Authorization": f"Bearer {r.json()['token']}"}


async def test_mark_count_unmark_and_limits(anon, client):
    a, b = await _customer(anon, "a@x.mx"), await _customer(anon, "b@x.mx")
    d = (today() + timedelta(days=2)).isoformat()
    r = await anon.post("/api/v1/public/me/visits", json={"day": d, "period": "tarde"}, headers=a)
    assert r.status_code == 201
    await anon.post("/api/v1/public/me/visits", json={"day": d, "period": "tarde"}, headers=a)      # twice: still one
    await anon.post("/api/v1/public/me/visits", json={"day": d, "period": "tarde"}, headers=b)
    pub = (await anon.get("/api/v1/public/visits")).json()
    slot = next(s for x in pub["days"] if x["day"] == d for s in x["slots"] if s["period"] == "tarde")
    assert slot == {"period": "tarde", "count": 2, "mine": False} and "name" not in str(pub)
    mine = (await anon.get("/api/v1/public/visits", headers=a)).json()
    assert next(s for x in mine["days"] if x["day"] == d for s in x["slots"] if s["period"] == "tarde")["mine"]
    left = (await anon.delete("/api/v1/public/me/visits", params={"day": d, "period": "tarde"}, headers=a)).json()
    assert next(s for x in left["days"] if x["day"] == d for s in x["slots"] if s["period"] == "tarde")["count"] == 1
    for bad in ({"day": d, "period": "madrugada"}, {"day": (today() - timedelta(days=1)).isoformat(), "period": "tarde"},
                {"day": (today() + timedelta(days=40)).isoformat(), "period": "tarde"}):
        assert (await anon.post("/api/v1/public/me/visits", json=bad, headers=a)).status_code == 400
    assert (await anon.post("/api/v1/public/me/visits", json={"day": d, "period": "tarde"})).status_code == 401
    await anon.post("/api/v1/public/me/visits", json={"day": today().isoformat(), "period": "noche"}, headers=b)
    dash = (await client.get("/api/v1/dashboard")).json()["visits_today"]
    assert next(s for s in dash if s["period"] == "noche")["count"] == 1
