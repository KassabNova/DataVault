from app.models.game import Game
from seed import GAMES


async def test_health(client):
    resp = await client.get("/health")
    assert resp.status_code == 200
    assert resp.json()["status"] == "ok"


async def test_games_list_empty_on_fresh_db(client):
    resp = await client.get("/api/v1/games")
    assert resp.status_code == 200
    assert resp.json() == []


async def test_games_list_returns_seeded_games(client, db):
    db.add_all(Game(**g) for g in GAMES)
    await db.commit()

    resp = await client.get("/api/v1/games")

    assert resp.status_code == 200
    assert {g["id"] for g in resp.json()} == {g["id"] for g in GAMES}


async def test_each_test_starts_with_a_clean_db(client):
    # Runs after the seeding test; must not see its rows.
    resp = await client.get("/api/v1/games")
    assert resp.json() == []


async def test_health_reports_db_and_version(anon, monkeypatch):
    monkeypatch.setenv("GIT_COMMIT", "abc1234")
    r = await anon.get("/health")
    assert r.status_code == 200 and r.json() == {"status": "ok", "version": "abc1234"}

    class Broken:
        def connect(self):
            raise RuntimeError("disk gone")
    import app.database
    monkeypatch.setattr(app.database, "engine", Broken())
    r = await anon.get("/health")
    assert r.status_code == 503 and r.json()["status"] == "error"
