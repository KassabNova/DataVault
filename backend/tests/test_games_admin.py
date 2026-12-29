"""E4 task 7: game support page (R1)."""
import json

import pytest

from app.jobs.handlers.tcgcsv_sync import TcgcsvSyncHandler
from app.jobs.runner import RunContext
from app.database import async_session
from app.models.game import Game
from app.routers import games as games_router

from tests.test_tcgcsv import riftbound, run_sync, snapshot  # noqa: F401


@pytest.fixture
async def synced(riftbound, snapshot, tmp_path):  # noqa: F811
    await run_sync(snapshot, tmp_path)


@pytest.fixture
def launched(monkeypatch):
    """Record runs the endpoint would launch instead of hitting tcgcsv.com."""
    started = []
    monkeypatch.setattr(games_router.scheduler, "launch", lambda factory, run_id: started.append(run_id))
    return started


async def test_admin_lists_counts_and_last_sync(synced, client):
    rows = (await client.get("/api/v1/admin/games")).json()
    rb = next(r for r in rows if r["id"] == "riftbound")
    assert rb["enabled"] and rb["catalog_source"] == "tcgcsv"
    assert rb["counts"]["sets"] == 16 and rb["counts"]["cards"] >= 1800 and rb["counts"]["sealed"] == 85
    assert rb["counts"]["priced_cards"] >= 1700
    assert rb["last_sync"]["status"] == "ok" and rb["last_sync"]["data_date"] == "2026-12-11"
    assert rb["failed_files"] == [] and rb["unclassified_sealed"] == 0


async def test_admin_shows_failed_files(riftbound, snapshot, tmp_path, client):  # noqa: F811
    (snapshot / "89" / "24819.csv").unlink()
    await run_sync(snapshot, tmp_path)
    rb = next(r for r in (await client.get("/api/v1/admin/games")).json() if r["id"] == "riftbound")
    assert [(f["group_id"], f["http_status"]) for f in rb["failed_files"]] == [(24819, 404)]


async def test_disable_hides_game_everywhere_but_keeps_data(synced, client, db):
    assert (await client.post("/api/v1/admin/games/riftbound/disable")).json()["enabled"] is False

    assert [g["id"] for g in (await client.get("/api/v1/games")).json()] == []
    assert len((await client.get("/api/v1/games", params={"include_disabled": True})).json()) == 1
    assert (await client.get("/api/v1/cards/search", params={"q": "Blazing Scorcher"})).json() == []
    assert (await client.get("/api/v1/cards/search", params={"q": "Blazing", "game": "riftbound"})).json() == []
    assert (await client.get("/api/v1/sets", params={"game": "riftbound"})).json() == []
    assert (await client.get("/api/v1/cards/browse", params={"game": "riftbound"})).json() == []
    assert (await client.get("/api/v1/catalog-products", params={"game": "riftbound"})).json() == []
    rb = next(r for r in (await client.get("/api/v1/admin/games")).json() if r["id"] == "riftbound")
    assert rb["counts"]["cards"] >= 1800  # data kept


async def test_enable_starts_full_download(synced, client, launched, db):
    await client.post("/api/v1/admin/games/riftbound/disable")
    body = (await client.post("/api/v1/admin/games/riftbound/enable")).json()
    assert body["enabled"] and body["full_download"] == "started" and launched == [body["run_id"]]
    from app.models.job import JobRun
    run = await db.get(JobRun, body["run_id"])
    params = json.loads(run.params)
    assert params["games"] == ["riftbound"] and params["force"] is True
    game = await db.get(Game, "riftbound")
    await db.refresh(game)
    assert game.enabled_at is not None
    assert (await client.get("/api/v1/cards/search", params={"q": "Blazing Scorcher"})).json()


async def test_enable_while_sync_running_is_queued(riftbound, client, launched, db):  # noqa: F811
    from app.jobs.runner import create_run, sync_jobs
    await sync_jobs(db)
    await create_run(db, "tcgcsv_sync", "manual")
    body = (await client.post("/api/v1/admin/games/riftbound/enable")).json()
    assert body["full_download"] == "queued_for_next_run" and launched == []


async def test_daily_sync_covers_enabled_games_riftbound_first(db):
    db.add_all([Game(id="mtg", name="Magic", tcgcsv_category_id=1, enabled=True),
                Game(id="riftbound", name="Riftbound", tcgcsv_category_id=89, enabled=True),
                Game(id="fab", name="FaB", tcgcsv_category_id=62, enabled=False),
                Game(id="custom", name="No TCGCSV", enabled=True)])
    await db.commit()
    ctx = RunContext(run_id=0, trigger="schedule", params={}, session_factory=async_session)
    assert await TcgcsvSyncHandler()._games(ctx) == ["riftbound", "mtg"]


async def test_unknown_game_404(client):
    assert (await client.post("/api/v1/admin/games/nope/enable")).status_code == 404
