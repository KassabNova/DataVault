"""Juegos de mesa catalog filters and facet counts."""
from app.services import board_games as bg


async def _game(client, name, price, qty=1, **info):
    s = (await client.post("/api/v1/skus", json={"category_id": "board_game", "name": name, "shelf_price_cents": price,
                                                  "quantity": qty, "available_online": True})).json()
    await client.patch(f"/api/v1/skus/{s['id']}", json={"online_quantity": qty})
    r = await client.put(f"/api/v1/skus/{s['id']}/board-game", json=info)
    assert r.status_code == 200, r.text
    return s


async def test_filters_facets_and_occasions(client, anon):
    await _game(client, "Pandemic", 90000, language="es", min_players=2, max_players=4, min_minutes=45, max_minutes=45,
                level="medio", min_age=8, game_type="base", mechanics=["Cooperativo", "Gestión de recursos"], publisher="Z-Man")
    await _game(client, "Codenames", 45000, language="es", min_players=2, max_players=8, min_minutes=15, max_minutes=15,
                level="ligero", min_age=14, game_type="base", mechanics=["Deducción", "Equipos"], occasions=["para-fiestas"],
                publisher="Devir", compare_at_cents=55000)
    await _game(client, "Brass: Birmingham", 180000, qty=0, language="en", min_players=2, max_players=4, min_minutes=60, max_minutes=120,
                level="exigente", min_age=14, game_type="base", mechanics=["Gestión de recursos"], publisher="Roxley")
    g = lambda **p: anon.get("/api/v1/public/shop/board-games", params=p)  # noqa: E731
    all_ = (await g()).json()
    assert all_["total"] == 3 and all_["facets"]["ocasion"] == {"en-espanol": 2, "para-dos": 3, "cooperativos": 1, "para-fiestas": 1,
                                                                  "baratos": 1, "estrategicos": 1}
    assert [i["name"] for i in (await g(stock=True)).json()["items"]] == ["Codenames", "Pandemic"]
    assert [i["name"] for i in (await g(jugadores="6")).json()["items"]] == ["Codenames"]
    assert [i["name"] for i in (await g(duracion="0-30")).json()["items"]] == ["Codenames"]
    assert {i["name"] for i in (await g(idioma="es,en")).json()["items"]} == {"Codenames", "Pandemic", "Brass: Birmingham"}  # OR inside a group
    assert [i["name"] for i in (await g(mecanica="Gestión de recursos,Cooperativo")).json()["items"]] == ["Pandemic"]       # AND for mechanics
    assert [i["name"] for i in (await g(oferta="si")).json()["items"]] == ["Codenames"]
    assert [i["name"] for i in (await g(edad="10")).json()["items"]] == ["Pandemic"]
    assert [i["name"] for i in (await g(precio="100000-200000")).json()["items"]] == ["Brass: Birmingham"]
    r = (await g(nivel="ligero")).json()
    assert r["total"] == 1 and r["facets"]["nivel"] == {"medio": 1, "ligero": 1, "exigente": 1}   # own group still shows its options
    assert [i["name"] for i in (await g(q="devir")).json()["items"]] == ["Codenames"]
    assert (await anon.get("/api/v1/public/shop/board-games/options")).json()["mecanica"]["Draft"] == "Draft"


async def test_board_game_info_validation(client):
    s = await _game(client, "Catan", 80000)
    bad = await client.put(f"/api/v1/skus/{s['id']}/board-game", json={"mechanics": ["Inventada"]})
    assert bad.status_code == 422
    assert (await client.put(f"/api/v1/skus/{s['id']}/board-game", json={"min_players": 4, "max_players": 2})).status_code == 422
    acc = (await client.post("/api/v1/skus", json={"category_id": "accessory", "name": "Micas", "shelf_price_cents": 100})).json()
    assert (await client.put(f"/api/v1/skus/{acc['id']}/board-game", json={})).status_code == 422
    assert (await client.delete(f"/api/v1/admin/skus/{s['id']}")).status_code == 200


def test_ranges():
    item = {"price_cents": 50000, "available": 0, "info": {**bg.info_dict(None), "min_minutes": 30, "max_minutes": 60}}
    assert bg.facts(item)["duracion"] == {"30-60"} and bg.facts(item)["precio"] == {"50000-100000"}
