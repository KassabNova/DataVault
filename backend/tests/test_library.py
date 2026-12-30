"""E10 Ludoteca: games, copies, public filters, visits, loans, stats, CSV import, BGG adapter."""
import io
from pathlib import Path

import httpx

from app.library import bgg

FIX = Path(__file__).parent / "fixtures" / "bgg"


async def _game(client, title, copies=("es",), **kw):
    g = (await client.post("/api/v1/library/games", json={"title": title, **kw})).json()
    cs = [(await client.post("/api/v1/library/copies", json={"game_id": g["id"], "language": lang})).json() for lang in copies]
    return g, cs


async def test_public_filters_availability_and_detail(client, anon):
    azul, (c1,) = await _game(client, "Azul", players_min=2, players_max=4, minutes_min=30, minutes_max=45, age_min=8,
                              complexity=1.8, text_dependence="none", tags=["Abstracto"])
    await _game(client, "Gloomhaven", copies=("en",), players_min=1, players_max=4, minutes_min=60, minutes_max=120,
                age_min=14, complexity=3.9, text_dependence="heavy")
    retired, (rc,) = await _game(client, "Viejo")
    await client.patch(f"/api/v1/library/copies/{rc['id']}", json={"status": "retired"})
    assert c1["code"] == "L001"
    g = lambda **p: anon.get("/api/v1/public/library/games", params=p)  # noqa: E731
    assert [x["title"] for x in (await g()).json()["items"]] == ["Azul", "Gloomhaven"]            # retired-only hidden
    assert [x["title"] for x in (await g(players="5-")).json()["items"]] == []
    assert [x["title"] for x in (await g(players="2")).json()["items"]] == ["Azul", "Gloomhaven"]
    assert [x["title"] for x in (await g(minutes="0-30")).json()["items"]] == []
    assert [x["title"] for x in (await g(minutes="30-60")).json()["items"]] == ["Azul"]
    assert [x["title"] for x in (await g(lang="es")).json()["items"]] == ["Azul"]
    assert [x["title"] for x in (await g(text="none")).json()["items"]] == ["Azul"]
    assert [x["title"] for x in (await g(complexity="3")).json()["items"]] == ["Gloomhaven"]
    assert [x["title"] for x in (await g(age="10")).json()["items"]] == ["Azul"]
    d = (await anon.get(f"/api/v1/public/library/games/{azul['slug']}")).json()
    assert d["state"] == "disponible" and d["copies"] == [{"language": "es", "edition": None, "free": True}]
    assert (await anon.get("/api/v1/public/library/games/viejo")).status_code == 404
    info = (await anon.get("/api/v1/public/library/info")).json()
    assert info["fee_cents"] == 7000 and info["rules"]
    assert (await anon.post("/api/v1/library/games", json={"title": "x"})).status_code == 401


async def test_visit_lend_one_at_a_time_return_missing_and_stats(client, anon):
    _, (a,) = await _game(client, "Azul")
    _, (b,) = await _game(client, "Catan")
    v = (await client.post("/api/v1/library/visits", json={"people": 3, "table_label": "Mesa 4"})).json()
    assert (await client.post("/api/v1/library/loans", json={"visit_id": v["id"], "code": a["code"].lower()})).status_code == 201
    one = await client.post("/api/v1/library/loans", json={"visit_id": v["id"], "code": b["code"]})
    assert one.status_code == 409 and "un juego" in one.json()["detail"]
    assert (await client.post("/api/v1/library/loans", json={"visit_id": v["id"], "code": b["code"], "override": True})).status_code == 201
    v2 = (await client.post("/api/v1/library/visits", json={})).json()
    assert (await client.post("/api/v1/library/loans", json={"visit_id": v2["id"], "code": a["code"]})).status_code == 409   # on loan
    pub = (await anon.get("/api/v1/public/library/games")).json()["items"]
    assert {x["title"]: x["state"] for x in pub} == {"Azul": "en_mesa", "Catan": "en_mesa"}
    opened = (await client.get("/api/v1/library/loans/open")).json()
    assert [x["table"] for x in opened] == ["Mesa 4", "Mesa 4"]
    assert (await client.patch(f"/api/v1/library/visits/{v['id']}", json={"close": True})).status_code == 409
    assert (await client.post(f"/api/v1/library/loans/{opened[0]['id']}/return", json={"complete": False})).status_code == 422
    await client.post(f"/api/v1/library/loans/{opened[0]['id']}/return", json={"complete": False, "note": "falta 1 loseta azul"})
    await client.post(f"/api/v1/library/loans/{opened[1]['id']}/return", json={"complete": True})
    copies = {c["code"]: c for c in (await client.get("/api/v1/library/copies")).json()}
    assert copies[a["code"]]["status"] == "missing_pieces" and "loseta" in copies[a["code"]]["condition_notes"]
    assert copies[b["code"]]["status"] == "available"
    assert (await client.patch(f"/api/v1/library/visits/{v['id']}", json={"close": True})).json()["closed_at"]
    st = (await client.get("/api/v1/library/stats", params={"days": 30})).json()
    assert {x["title"] for x in st["most_played"]} == {"Azul", "Catan"} and st["people"] == 4
    hist = (await client.get(f"/api/v1/library/copies/{a['id']}/history")).json()
    assert hist["loans"][0]["note"] == "falta 1 loseta azul"
    # library copies never count as sale inventory
    assert (await client.get("/api/v1/dashboard")).json()["inventory"]["estimated_value_cents"] == 0


async def test_pos_info_creates_access_sku_once(client):
    a = (await client.get("/api/v1/library/pos-info")).json()
    assert a["access"]["shelf_price_cents"] == 7000 and a["access"]["category_id"] == "service" and a["drink"] is None
    assert (await client.get("/api/v1/library/pos-info")).json()["access"]["id"] == a["access"]["id"]


async def test_csv_import(client):
    data = "titulo,idioma,copias,jugadores_min,jugadores_max,minutos,edad\nAzul,es,2,2,4,40,8\nDixit,multi,1,3,8,30,8\nX,klingon,1,,,,\n"
    r = (await client.post("/api/v1/library/import", files={"file": ("l.csv", io.BytesIO(data.encode()), "text/csv")})).json()
    assert (r["games"], r["copies"], len(r["errors"])) == (3, 3, 1)
    assert sorted(c["code"] for c in (await client.get("/api/v1/library/copies")).json()) == ["L001", "L002", "L003"]


def test_bgg_parsers_against_recorded_xml():
    s = bgg.parse_search((FIX / "search_azul.xml").read_text())
    assert s[0] == {"bgg_id": 230802, "title": "Azul", "year": 2017}
    t = bgg.parse_thing((FIX / "thing_230802.xml").read_text())
    assert (t["title"], t["players_min"], t["players_max"], t["minutes_min"], t["minutes_max"], t["age_min"]) == ("Azul", 2, 4, 30, 45, 8)
    assert t["complexity"] == 1.77 and t["players_best"] == [2] and "Tile Placement" in t["tags"]
    assert t["cover_url"].endswith("azul.jpg") and t["summary"].startswith("Introduced")


async def test_bgg_client_sends_token_and_needs_one(client, monkeypatch):
    seen = {}

    def handler(req: httpx.Request):
        seen["auth"] = req.headers.get("authorization")
        return httpx.Response(200, text=(FIX / "search_azul.xml").read_text())
    rows = await bgg.search("tok123", "azul", transport=httpx.MockTransport(handler))
    assert seen["auth"] == "Bearer tok123" and rows[0]["title"] == "Azul"
    assert (await client.get("/api/v1/library/bgg/search", params={"q": "azul"})).status_code == 409   # no token configured
