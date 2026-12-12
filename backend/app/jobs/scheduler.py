"""Scheduler loop (E0 R6.2, R6.3). One asyncio task in the app process."""
from __future__ import annotations

import asyncio
import logging
from datetime import datetime, time, timedelta

from sqlalchemy import select
from sqlalchemy.ext.asyncio import async_sessionmaker

from app.jobs.runner import REGISTRY, create_run, execute_run, is_running, recover_interrupted, sync_jobs
from app.models.job import Job, JobRun

logger = logging.getLogger(__name__)

TICK_SECONDS = 30
_tasks: set[asyncio.Task] = set()


def is_due(kind: str, value: str | None, last_scheduled_start: datetime | None, now: datetime) -> bool:
    """Pure schedule check (UTC).

    daily_utc "HH:MM": due once per day, at or after HH:MM, if no scheduled run
    started since today's HH:MM.  interval "<seconds>": due when the last
    scheduled run started at least that long ago (or never ran)."""
    if kind == "daily_utc" and value:
        hh, mm = (int(x) for x in value.split(":"))
        slot = datetime.combine(now.date(), time(hh, mm))
        if now < slot:
            return False
        return last_scheduled_start is None or last_scheduled_start < slot
    if kind == "interval" and value:
        return last_scheduled_start is None or now - last_scheduled_start >= timedelta(seconds=int(value))
    return False


def launch(session_factory: async_sessionmaker, run_id: int) -> asyncio.Task:
    task = asyncio.create_task(execute_run(session_factory, run_id))
    _tasks.add(task)
    task.add_done_callback(_tasks.discard)
    return task


async def tick(session_factory: async_sessionmaker, now: datetime | None = None) -> list[int]:
    """Start every due job. Returns the started run ids."""
    now = now or datetime.utcnow()
    started = []
    async with session_factory() as db:
        jobs = (await db.execute(select(Job).where(Job.enabled.is_(True)))).scalars().all()
        for job in jobs:
            if job.name not in REGISTRY or await is_running(db, job.name):
                continue
            last = (await db.execute(select(JobRun.started_at).where(
                JobRun.job_name == job.name, JobRun.trigger == "schedule")
                .order_by(JobRun.started_at.desc()).limit(1))).scalar_one_or_none()
            # A job that never ran counts from when it was registered, so a fresh
            # install doesn't start every interval job at boot.
            if is_due(job.schedule_kind, job.schedule_value, last or job.updated_at, now):
                run = await create_run(db, job.name, "schedule", now=now)
                started.append(run.id)
    for run_id in started:
        launch(session_factory, run_id)
    return started


async def scheduler_loop(session_factory: async_sessionmaker) -> None:
    async with session_factory() as db:
        await sync_jobs(db)
        for run_id in await recover_interrupted(db):
            logger.info("resuming interrupted job run as run %s", run_id)
            launch(session_factory, run_id)
    while True:
        try:
            await tick(session_factory)
        except Exception:  # noqa: BLE001
            logger.exception("scheduler tick failed")
        await asyncio.sleep(TICK_SECONDS)
