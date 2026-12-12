"""Background jobs (E0 R6).

A job handler plans items, processes them one by one, and finalizes the run.
The runner owns persistence, retries with backoff, resume after restart and
the dashboard alerts. Run state lives in job / job_run / job_item.
"""
from __future__ import annotations

import asyncio
import json
import logging
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from typing import Any, Awaitable, Callable

from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.models.job import Job, JobItem, JobRun

logger = logging.getLogger(__name__)

TERMINAL = {"succeeded", "partial", "failed", "interrupted", "skipped"}


@dataclass
class ItemSpec:
    key: str
    payload: dict = field(default_factory=dict)
    label: str | None = None


class SkipRun(Exception):
    """Raised by plan() when there's nothing to do (e.g. source not updated)."""


@dataclass
class RunContext:
    run_id: int
    trigger: str
    params: dict
    session_factory: async_sessionmaker
    state: dict = field(default_factory=dict)  # handler scratch space for this process
    summary: dict = field(default_factory=dict)  # persisted as job_run.summary


class JobHandler:
    name: str = ""
    schedule_kind: str = "manual"  # daily_utc | interval | manual
    schedule_value: str | None = None
    max_attempts: int = 5
    resumable: bool = True
    retry_base_seconds: float = 30.0
    retry_max_seconds: float = 900.0

    async def plan(self, ctx: RunContext) -> list[ItemSpec]:
        raise NotImplementedError

    async def process(self, ctx: RunContext, item: ItemSpec) -> dict | None:
        raise NotImplementedError

    async def before_item(self, ctx: RunContext, index: int, total: int) -> None:
        """Hook for pacing between items."""

    async def finalize(self, ctx: RunContext, ok: list[str], failed: list[str]) -> None:
        """Called once after all items finished (also when some failed)."""

    async def close(self, ctx: RunContext) -> None:
        """Always called when the run ends, to release clients and files."""


REGISTRY: dict[str, JobHandler] = {}


def register(handler: JobHandler) -> JobHandler:
    REGISTRY[handler.name] = handler
    return handler


def _dumps(value: Any) -> str | None:
    return json.dumps(value, default=str) if value is not None else None


async def sync_jobs(db: AsyncSession) -> None:
    """Make sure every registered handler has a job row. Existing rows keep
    their schedule and enabled flag (they may have been changed by the owner)."""
    for h in REGISTRY.values():
        if await db.get(Job, h.name) is None:
            db.add(Job(name=h.name, schedule_kind=h.schedule_kind, schedule_value=h.schedule_value,
                       max_attempts=h.max_attempts, resumable=h.resumable, enabled=True))
    await db.commit()


async def is_running(db: AsyncSession, job_name: str) -> bool:
    return (await db.execute(select(JobRun.id).where(
        JobRun.job_name == job_name, JobRun.status == "running").limit(1))).first() is not None


async def create_run(db: AsyncSession, job_name: str, trigger: str, params: dict | None = None,
                     retry_of: int | None = None, now: datetime | None = None) -> JobRun:
    if job_name not in REGISTRY:
        raise KeyError(f"unknown job {job_name}")
    if await is_running(db, job_name):
        raise RuntimeError(f"{job_name} is already running")
    run = JobRun(job_name=job_name, trigger=trigger, status="running", params=_dumps(params or {}),
                 retry_of_run_id=retry_of, started_at=now or datetime.utcnow())
    db.add(run)
    await db.flush()
    job = await db.get(Job, job_name)
    if job:
        job.last_run_id = run.id
    await db.commit()
    return run


async def execute_run(session_factory: async_sessionmaker, run_id: int,
                      sleep: Callable[[float], Awaitable[None]] = asyncio.sleep,
                      state: dict | None = None) -> JobRun:
    """Run a created job_run to completion. `state` pre-fills the handler's
    scratch space (used by tests and scripts to inject clients)."""
    async with session_factory() as db:
        run = await db.get(JobRun, run_id)
        handler = REGISTRY[run.job_name]
        job = await db.get(Job, run.job_name)
        max_attempts = int(json.loads(run.params or "{}").get("_max_attempts", job.max_attempts if job else handler.max_attempts))
        params = json.loads(run.params or "{}")
        ctx = RunContext(run_id=run.id, trigger=run.trigger, params=params, session_factory=session_factory,
                         state={**(state or {}), "_job_name": run.job_name})
        retry_base = float(params.get("_retry_base_seconds", handler.retry_base_seconds))
        existing = (await db.execute(select(JobItem).where(JobItem.run_id == run_id))).scalars().all()

    try:
        if not existing:  # a fresh run plans its items; retry/resume runs come with items
            specs = await handler.plan(ctx)
            async with session_factory() as db:
                for i, s in enumerate(specs):
                    db.add(JobItem(run_id=run_id, seq=i, key=s.key, label=s.label, status="pending",
                                   payload=_dumps(s.payload)))
                await db.commit()
    except SkipRun as exc:
        return await _finish(session_factory, run_id, "skipped", ctx, error=str(exc) or None)
    except Exception as exc:  # noqa: BLE001
        logger.exception("job %s plan failed", handler.name)
        return await _finish(session_factory, run_id, "failed", ctx, error=f"plan: {exc}")

    while True:
        async with session_factory() as db:
            items = (await db.execute(select(JobItem).where(
                JobItem.run_id == run_id, JobItem.status.in_(("pending", "running"))).order_by(JobItem.seq))).scalars().all()
            total = (await db.execute(select(JobItem.id).where(JobItem.run_id == run_id))).all()
        if not items:
            break
        now = datetime.utcnow()
        due = [i for i in items if i.next_attempt_at is None or i.next_attempt_at <= now]
        if not due:
            wake = min(i.next_attempt_at for i in items)
            await sleep(max(0.0, (wake - now).total_seconds()))
            continue
        for item in due:
            await handler.before_item(ctx, item.seq, len(total))
            spec = ItemSpec(key=item.key, payload=json.loads(item.payload or "{}"), label=item.label)
            try:
                result = await handler.process(ctx, spec)
            except Exception as exc:  # noqa: BLE001
                async with session_factory() as db:
                    row = await db.get(JobItem, item.id)
                    row.attempts += 1
                    row.last_error = f"{type(exc).__name__}: {exc}"[:2000]
                    if row.attempts >= max_attempts:
                        row.status = "failed"
                        row.finished_at = datetime.utcnow()
                    else:
                        row.status = "pending"
                        delay = min(retry_base * 2 ** (row.attempts - 1), handler.retry_max_seconds)
                        row.next_attempt_at = datetime.utcnow() + timedelta(seconds=delay)
                    await db.commit()
                logger.warning("job %s item %s attempt failed: %s", handler.name, item.key, exc)
            else:
                async with session_factory() as db:
                    row = await db.get(JobItem, item.id)
                    row.attempts += 1
                    row.status = "ok"
                    row.last_error = None
                    row.result = _dumps(result)
                    row.finished_at = datetime.utcnow()
                    await db.commit()

    async with session_factory() as db:
        items = (await db.execute(select(JobItem).where(JobItem.run_id == run_id))).scalars().all()
    ok = [i.key for i in items if i.status == "ok"]
    failed = [i.key for i in items if i.status == "failed"]
    try:
        await handler.finalize(ctx, ok, failed)
    except Exception as exc:  # noqa: BLE001
        logger.exception("job %s finalize failed", handler.name)
        return await _finish(session_factory, run_id, "failed", ctx, error=f"finalize: {exc}")
    status = "succeeded" if not failed else ("failed" if not ok else "partial")
    return await _finish(session_factory, run_id, status, ctx)


async def _finish(session_factory, run_id, status, ctx: RunContext, error: str | None = None) -> JobRun:
    try:
        await REGISTRY[ctx.state.get("_job_name", "")].close(ctx) if ctx.state.get("_job_name") in REGISTRY else None
    except Exception:  # noqa: BLE001
        logger.exception("job close failed")
    async with session_factory() as db:
        run = await db.get(JobRun, run_id)
        items = (await db.execute(select(JobItem.status).where(JobItem.run_id == run_id))).scalars().all()
        run.status = status
        run.finished_at = datetime.utcnow()
        run.items_total = len(items)
        run.items_ok = sum(1 for s in items if s == "ok")
        run.items_failed = sum(1 for s in items if s == "failed")
        run.error = error
        run.summary = _dumps(ctx.summary) if ctx.summary else None
        await db.commit()
        await db.refresh(run)
        return run


async def start_retry_run(db: AsyncSession, run_id: int, trigger: str = "retry") -> JobRun:
    """New run containing only the items of `run_id` that did not finish ok."""
    source = await db.get(JobRun, run_id)
    if source is None:
        raise KeyError(f"run {run_id} not found")
    items = (await db.execute(select(JobItem).where(
        JobItem.run_id == run_id, JobItem.status != "ok").order_by(JobItem.seq))).scalars().all()
    if not items:
        raise ValueError("nothing to retry")
    params = json.loads(source.params or "{}")
    run = await create_run(db, source.job_name, trigger, {**params, "retry_of": run_id}, retry_of=run_id)
    for i in items:
        db.add(JobItem(run_id=run.id, seq=i.seq, key=i.key, label=i.label, status="pending", payload=i.payload))
    await db.commit()
    return run


async def recover_interrupted(db: AsyncSession) -> list[int]:
    """On startup: runs left `running` by a restart become `interrupted`.
    Returns new resume runs for resumable jobs (not started yet)."""
    stuck = (await db.execute(select(JobRun).where(JobRun.status == "running"))).scalars().all()
    for r in stuck:
        r.status = "interrupted"
        r.finished_at = datetime.utcnow()
        r.error = "app restarted during the run"
        await db.execute(update(JobItem).where(JobItem.run_id == r.id, JobItem.status == "running").values(status="pending"))
    await db.commit()
    resumed = []
    for r in stuck:
        job = await db.get(Job, r.job_name)
        handler = REGISTRY.get(r.job_name)
        if not handler or not (job.resumable if job else handler.resumable):
            continue
        try:
            new = await start_retry_run(db, r.id, trigger="resume")
        except ValueError:
            continue  # plan never ran, or every item had finished
        resumed.append(new.id)
    return resumed
