"""E0 task 8: job runner, scheduler, resume, alerts, retry-failed (R6)."""
import asyncio
from datetime import datetime

import pytest
from sqlalchemy import select

from app.database import async_session
from app.jobs.runner import (REGISTRY, ItemSpec, JobHandler, SkipRun, create_run, execute_run,
                             recover_interrupted, register, start_retry_run, sync_jobs)
from app.jobs import scheduler
from app.jobs.scheduler import is_due, tick
from app.models.job import Job, JobItem, JobRun


class FakeHandler(JobHandler):
    name = "fake"
    schedule_kind = "manual"
    retry_base_seconds = 0
    max_attempts = 3

    def __init__(self):
        self.keys = ["a", "b", "c"]
        self.fail_always: set[str] = set()
        self.fail_once: set[str] = set()
        self.processed: list[str] = []
        self.finalized = None
        self.skip = False

    async def plan(self, ctx):
        if self.skip:
            raise SkipRun("nothing new")
        return [ItemSpec(k, {"n": i}) for i, k in enumerate(self.keys)]

    async def process(self, ctx, item):
        self.processed.append(item.key)
        if item.key in self.fail_always:
            raise RuntimeError(f"boom {item.key}")
        if item.key in self.fail_once:
            self.fail_once.discard(item.key)
            raise RuntimeError("flaky")
        return {"n": item.payload["n"]}

    async def finalize(self, ctx, ok, failed):
        self.finalized = (sorted(ok), sorted(failed))
        ctx.summary["done"] = len(ok)


@pytest.fixture
async def fake(db):
    h = FakeHandler()
    previous = REGISTRY.get("fake")
    register(h)
    await sync_jobs(db)
    yield h
    if previous:
        REGISTRY["fake"] = previous
    else:
        REGISTRY.pop("fake", None)


async def _run(trigger="manual"):
    async with async_session() as db:
        run = await create_run(db, "fake", trigger)
    return await execute_run(async_session, run.id)


async def test_all_items_succeed(fake):
    run = await _run()
    assert (run.status, run.items_total, run.items_ok, run.items_failed) == ("succeeded", 3, 3, 0)
    assert fake.finalized == (["a", "b", "c"], [])
    assert '"done": 3' in run.summary


async def test_flaky_item_is_retried(fake):
    fake.fail_once = {"b"}
    run = await _run()
    assert run.status == "succeeded"
    assert fake.processed.count("b") == 2


async def test_item_fails_after_max_attempts_and_run_is_partial(fake, db):
    fake.fail_always = {"b"}
    run = await _run()
    assert run.status == "partial" and run.items_failed == 1
    assert fake.processed.count("b") == 3
    item = (await db.execute(select(JobItem).where(JobItem.run_id == run.id, JobItem.key == "b"))).scalar_one()
    assert item.status == "failed" and "boom b" in item.last_error


async def test_all_items_failing_is_failed(fake):
    fake.fail_always = {"a", "b", "c"}
    assert (await _run()).status == "failed"


async def test_skip(fake):
    fake.skip = True
    run = await _run()
    assert run.status == "skipped" and run.items_total == 0


async def test_no_overlapping_runs(fake, db):
    await create_run(db, "fake", "manual")
    with pytest.raises(RuntimeError, match="already running"):
        await create_run(db, "fake", "manual")


async def test_retry_failed_contains_only_failed_items(fake):
    fake.fail_always = {"b"}
    first = await _run()
    fake.fail_always = set()
    fake.processed.clear()
    async with async_session() as db:
        retry = await start_retry_run(db, first.id)
    run = await execute_run(async_session, retry.id)
    assert fake.processed == ["b"]
    assert run.status == "succeeded" and run.retry_of_run_id == first.id


async def test_interrupted_run_resumes_only_unfinished_items(fake, db):
    run = await create_run(db, "fake", "schedule")
    for i, (key, status) in enumerate([("a", "ok"), ("b", "running"), ("c", "pending")]):
        db.add(JobItem(run_id=run.id, seq=i, key=key, status=status, payload='{"n": 0}'))
    await db.commit()

    resumed = await recover_interrupted(db)

    await db.refresh(run)
    assert run.status == "interrupted"
    assert len(resumed) == 1
    new = await execute_run(async_session, resumed[0])
    assert sorted(fake.processed) == ["b", "c"] and new.trigger == "resume"


@pytest.mark.parametrize("kind, value, last, now, due", [
    ("daily_utc", "21:00", None, datetime(2026, 12, 12, 20, 59), False),
    ("daily_utc", "21:00", None, datetime(2026, 12, 12, 21, 0), True),
    ("daily_utc", "21:00", datetime(2026, 12, 12, 21, 0, 30), datetime(2026, 12, 12, 23, 0), False),
    ("daily_utc", "21:00", datetime(2026, 12, 11, 21, 0), datetime(2026, 12, 12, 21, 5), True),
    ("daily_utc", "21:00", datetime(2026, 12, 11, 21, 0), datetime(2026, 12, 12, 3, 0), False),
    ("interval", "3600", None, datetime(2026, 12, 12, 1, 0), True),
    ("interval", "3600", datetime(2026, 12, 12, 0, 30), datetime(2026, 12, 12, 1, 0), False),
    ("interval", "3600", datetime(2026, 12, 12, 0, 0), datetime(2026, 12, 12, 1, 0), True),
    ("manual", None, None, datetime(2026, 12, 12, 1, 0), False),
])
def test_is_due(kind, value, last, now, due):
    assert is_due(kind, value, last, now) is due


async def test_tick_starts_due_jobs_once(fake, db):
    job = await db.get(Job, "fake")
    job.schedule_kind, job.schedule_value = "daily_utc", "21:00"
    job.updated_at = datetime(2026, 12, 12, 8, 0)
    for other in (await db.execute(select(Job).where(Job.name != "fake"))).scalars():
        other.enabled = False
    await db.commit()
    now = datetime(2026, 12, 12, 21, 1)

    first = await tick(async_session, now)
    second = await tick(async_session, now)  # same slot: still running
    await asyncio.gather(*list(scheduler._tasks))
    third = await tick(async_session, now)   # same slot: already ran

    assert len(first) == 1 and second == [] and third == []


async def test_alerts_and_retry_endpoint(fake, client):
    fake.fail_always = {"c"}
    run = await _run()

    alerts = (await client.get("/api/v1/jobs/alerts")).json()
    mine = [a for a in alerts if a["job"] == "fake"]
    assert mine and mine[0]["id"] == run.id
    assert [i["key"] for i in mine[0]["failed_items"]] == ["c"]

    assert (await client.post(f"/api/v1/jobs/runs/{run.id}/acknowledge")).status_code == 200
    assert [a for a in (await client.get("/api/v1/jobs/alerts")).json() if a["job"] == "fake"] == []


async def test_jobs_list_includes_registered_jobs(client):
    names = {j["name"] for j in (await client.get("/api/v1/jobs")).json()}
    assert {"tcgcsv_sync", "scryfall_sync"} <= names
    tcg = next(j for j in (await client.get("/api/v1/jobs")).json() if j["name"] == "tcgcsv_sync")
    assert (tcg["schedule_kind"], tcg["schedule_value"]) == ("daily_utc", "21:00")


async def test_riftbound_card_sync_endpoint_redirects_to_tcgcsv(client, db):
    from app.models.game import Game
    db.add(Game(id="riftbound", name="Riftbound", catalog_source="tcgcsv", tcgcsv_category_id=89))
    await db.commit()
    resp = await client.post("/api/v1/sync/cards", params={"game_id": "riftbound"})
    assert resp.status_code == 409


async def test_new_interval_job_waits_one_interval(fake, db):
    job = await db.get(Job, "fake")
    job.schedule_kind, job.schedule_value = "interval", "3600"
    job.updated_at = datetime(2026, 12, 12, 8, 0)
    for other in (await db.execute(select(Job).where(Job.name != "fake"))).scalars():
        other.enabled = False
    await db.commit()

    assert await tick(async_session, datetime(2026, 12, 12, 8, 30)) == []
    started = await tick(async_session, datetime(2026, 12, 12, 9, 0))
    await asyncio.gather(*list(scheduler._tasks))
    assert len(started) == 1
