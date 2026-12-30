"""E9 task 8: Play! Pokémon events entered by staff from the event page's text."""
from datetime import date

from app.events_import.pokemon import parse

PAGE = """League Challenge - Kids Stop La Perla
Tournament ID: 27-01-000123
Saturday, January 16, 2027
1:00 PM
Pokémon TCG · Standard
Entry Fee: $150.00
Max Players: 32"""

PAGE_ES = """Copa de Liga (League Cup) Sector Seven
ID del torneo 27-02-004567
16 de febrero de 2027 · 18:30 h
Formato Estándar · Cuota 250 MXN"""


def test_parse_english_and_spanish():
    p = parse(PAGE, "", today=date(2026, 12, 30))
    assert (p["pokemon_id"], p["day"], p["start"], p["kind"], p["category"], p["format"], p["entry_fee_cents"], p["capacity"]) == \
        ("27-01-000123", "2027-01-16", "13:00", "tournament", "League Challenge", "Standard", 15000, 32)
    assert p["title"].startswith("League Challenge")
    q = parse(PAGE_ES)
    assert (q["pokemon_id"], q["day"], q["start"], q["category"], q["format"], q["entry_fee_cents"]) == \
        ("27-02-004567", "2027-02-16", "18:30", "League Cup", "Standard", 25000)
    assert parse("", "https://events.pokemon.com/EventLocator/Event?id=27-03-000001")["pokemon_id"] == "27-03-000001"
    assert parse("nada útil")["found"] == ["title"]


async def test_create_linked_and_no_duplicates(client, anon):
    body = {"title": "League Challenge", "kind": "tournament", "starts_at": "2027-01-16T19:00:00Z", "pokemon_id": "27-01-000123"}
    r = await client.post("/api/v1/events", json=body)
    assert r.status_code in (200, 201) and r.json()["source"] == "pokemon" and r.json()["game_id"] == "pokemon"
    assert (await client.post("/api/v1/events", json=body)).status_code == 409
    p = (await client.post("/api/v1/events/pokemon/parse", json={"text": PAGE})).json()
    assert p["existing_event_id"] == r.json()["id"]
    pub = (await anon.get(f"/api/v1/public/events/{r.json()['id']}")).json()
    assert pub["source"] == "pokemon"
    assert (await client.post("/api/v1/events", json={**body, "pokemon_id": "123"})).status_code == 422
