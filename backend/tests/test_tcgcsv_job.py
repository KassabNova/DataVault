"""E4 task 6: tcgcsv_sync job behaviour beyond test_tcgcsv.py (budget, resume,
retry of failed files)."""
import json

from sqlalchemy import select

from app.database import async_session
from app.jobs.handlers.tcgcsv_sync import DAILY_REQUEST_BUDGET
from app.jobs.runner import create_run, execute_run, start_retry_run, sync_jobs
from app.models.catalog import CurrentPrice
from app.models.job import JobItem, JobRun
from app.tcgcsv.client import LocalDirTransport, TcgcsvClient
from app.tcgcsv.files import FileStore

from tests.test_tcgcsv import riftbound, run_sync, set_day, snapshot  # noqa: F401


def _state(snapshot, tmp_path):
    client = TcgcsvClient(interval=0.0, transport=LocalDirTransport(snapshot))
    client.interval = 0
    return {"client": client, "store": FileStore(tmp_path / "tcgcsv")}


async def test_pacing_spreads_requests_over_the_window(riftbound, snapshot, tmp_path):  # noqa: F811
    state = _state(snapshot, tmp_path)
    from app.jobs.handlers.tcgcsv_sync import TcgcsvSyncHandler
    from app.jobs.runner import RunContext
    ctx = RunContext(run_id=0, trigger="manual", params={"games": ["riftbound"], "window_seconds": 3600},
                     session_factory=async_session, state=state)
    items = await TcgcsvSyncHandler().plan(ctx)
    assert len(items) == 16
    assert state["client"].interval == 3600 / 16


async def test_retry_failed_files_only(riftbound, snapshot, tmp_path, db):  # noqa: F811
    good = (snapshot / "89" / "24344.csv").read_bytes()
    (snapshot / "89" / "24344.csv").unlink()
    first = await run_sync(snapshot, tmp_path)
    assert first.status == "partial"

    (snapshot / "89" / "24344.csv").write_bytes(good)
    async with async_session() as s:
        retry = await start_retry_run(s, first.run_id)
    run = await execute_run(async_session, retry.id, state=_state(snapshot, tmp_path))

    assert run.status == "succeeded" and run.items_total == 1
    assert (await db.execute(select(CurrentPrice).where(CurrentPrice.stale.is_(True)))).first() is None


async def test_stops_when_daily_budget_is_used(riftbound, snapshot, tmp_path, db):  # noqa: F811
    await sync_jobs(db)
    db.add(JobRun(job_name="tcgcsv_sync", trigger="manual", status="succeeded",
                  summary=json.dumps({"requests": DAILY_REQUEST_BUDGET})))
    await db.commit()

    result = await run_sync(snapshot, tmp_path)

    assert result.status == "failed" and "budget" in result.error


async def test_full_run_records_requests_and_summary(riftbound, snapshot, tmp_path):  # noqa: F811
    result = await run_sync(snapshot, tmp_path)
    assert result.requests == 18  # last-updated + Groups.csv + 16 groups
    assert result.stats["prices"] == 2509
    assert result.groups == 16
