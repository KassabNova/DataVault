"""E8 task 4b: Taller catalog, custom requests with photos, quote → order."""
import io

PW = "una-clave-segura"
import pytest


@pytest.fixture(autouse=True)
def _photos_in_tmp(tmp_path, monkeypatch):
    from app.config import settings
    monkeypatch.setattr(settings, "data_dir", tmp_path)


PNG = b"\x89PNG\r\n\x1a\n" + b"\x00" * 64


async def _customer(client, name, email):
    r = await client.post("/api/v1/public/auth/register", headers={"Authorization": ""},
                          json={"name": name, "email": email, "password": PW, "accept_terms": True})
    return {"Authorization": f"Bearer {r.json()['token']}"}


async def test_catalog_shows_stocked_and_made_to_order(client, anon):
    mk = lambda **kw: client.post("/api/v1/skus", json={"category_id": "printed_3d", "shelf_price_cents": 35000, **kw})  # noqa: E731
    a = (await mk(name="Inserto Wingspan", subtype="inserto", made_to_order=True, lead_time_days=5, available_online=True)).json()
    b = (await mk(name="Organizador de dados", subtype="organizador", quantity=2, available_online=True)).json()
    await client.patch(f"/api/v1/skus/{b['id']}", json={"online_quantity": 2})
    await mk(name="Sin publicar", made_to_order=True, available_online=False)
    await mk(name="Agotado", quantity=0, available_online=True)
    items = (await anon.get("/api/v1/public/taller/items")).json()["items"]
    assert sorted(i["name"] for i in items) == ["Inserto Wingspan", "Organizador de dados"]
    mto = next(i for i in items if i["id"] == a["id"])
    assert mto["made_to_order"] and mto["lead_time_days"] == 5
    assert [i["name"] for i in (await anon.get("/api/v1/public/taller/items", params={"subtype": "inserto"})).json()["items"]] == ["Inserto Wingspan"]
    assert (await client.post("/api/v1/skus", json={"category_id": "printed_3d", "name": "x", "shelf_price_cents": 1, "subtype": "otro"})).status_code == 422


async def test_request_with_photos_quote_accept_creates_order(client, anon, outbox):
    ana = await _customer(client, "Ana", "ana@x.mx")
    files = [("photos", ("caja.png", io.BytesIO(PNG), "image/png"))]
    r = await anon.post("/api/v1/public/taller/requests", headers=ana, files=files,
                        data={"description": "Inserto para Terraforming Mars con expansiones", "game": "Terraforming Mars"})
    assert r.status_code == 201, r.text
    req = r.json()
    assert len(req["photos"]) == 1 and outbox.messages()[-1]["X-Template"] == "taller_received"
    photo = req["photos"][0]
    assert (await anon.get(f"/api/v1/public/taller/requests/{req['id']}/photos/{photo}", headers=ana)).content == PNG
    # nobody else sees the photos: anonymous, another customer, a made-up name
    assert (await anon.get(f"/api/v1/public/taller/requests/{req['id']}/photos/{photo}")).status_code == 401
    beto = await _customer(client, "Beto", "beto@x.mx")
    assert (await anon.get(f"/api/v1/public/taller/requests/{req['id']}/photos/{photo}", headers=beto)).status_code == 404
    assert (await anon.get(f"/api/v1/taller/requests/{req['id']}/photos/{photo}")).status_code == 401
    assert (await anon.get(f"/api/v1/public/taller/requests/{req['id']}/photos/..%2F..%2Fstore.db", headers=ana)).status_code == 404
    assert (await client.get(f"/api/v1/taller/requests/{req['id']}/photos/{photo}")).status_code == 200
    # staff inbox and quote
    inbox = (await client.get("/api/v1/taller/requests")).json()
    assert [x["id"] for x in inbox] == [req["id"]] and inbox[0]["customer"]["email"] == "ana@x.mx"
    assert (await anon.post(f"/api/v1/public/taller/requests/{req['id']}/decision", headers=ana, json={"accept": True})).status_code == 409
    q = await client.patch(f"/api/v1/taller/requests/{req['id']}", json={"action": "quote", "quote_cents": 48000, "lead_time_days": 7,
                                                                          "staff_reply": "En PLA negro."})
    assert q.json()["status"] == "quoted" and outbox.messages()[-1]["X-Template"] == "taller_quote"
    acc = (await anon.post(f"/api/v1/public/taller/requests/{req['id']}/decision", headers=ana, json={"accept": True})).json()
    assert acc["status"] == "accepted" and acc["order_id"]
    order = (await client.get(f"/api/v1/orders/{acc['order_id']}")).json()
    assert order["total_cents"] == 48000 and order["status"] == "confirmed" and order["items"][0]["item_name"].startswith("Taller #")
    assert (await anon.get("/api/v1/public/taller/items")).json()["items"] == []   # the per-request SKU stays off the catalog
    assert (await client.patch(f"/api/v1/taller/requests/{req['id']}", json={"action": "reject"})).status_code == 409


async def test_request_validation(client, anon):
    ana = await _customer(client, "Ana", "ana@x.mx")
    assert (await anon.post("/api/v1/public/taller/requests", data={"description": "Un inserto"})).status_code == 401
    bad = [("photos", ("x.png", io.BytesIO(b"<svg onload=alert(1)>"), "image/png"))]
    assert (await anon.post("/api/v1/public/taller/requests", headers=ana, files=bad, data={"description": "Un inserto"})).status_code == 415
    many = [("photos", (f"{i}.png", io.BytesIO(PNG), "image/png")) for i in range(5)]
    assert (await anon.post("/api/v1/public/taller/requests", headers=ana, files=many, data={"description": "Un inserto"})).status_code == 422
    big = [("photos", ("b.png", io.BytesIO(PNG + b"\x00" * (6 * 1024 * 1024)), "image/png"))]
    assert (await anon.post("/api/v1/public/taller/requests", headers=ana, files=big, data={"description": "Un inserto"})).status_code == 413
    ok = (await anon.post("/api/v1/public/taller/requests", headers=ana, data={"description": "Un inserto"})).json()
    r = await anon.post(f"/api/v1/public/taller/requests/{ok['id']}/decision", headers=ana, json={"accept": False})
    assert r.json()["status"] == "cancelled"
