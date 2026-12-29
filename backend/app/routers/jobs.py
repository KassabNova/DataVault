"""Jobs API (E0 R6): list jobs and runs, run now, alerts, retry failed items.
Owner-only protection comes with E0 task 7."""
import json

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.security.deps import require_owner
from app.database import async_session, get_db
from app.jobs.runner import REGISTRY, create_run, start_retry_run, sync_jobs
from app.jobs.scheduler import launch
from app.models.job import Job, JobItem, JobRun
from datetime import datetime, timedelta

router = APIRouter(prefix="/api/v1/jobs", tags=["jobs"])


def run_dict(r: JobRun) -> dict:
    return {
        "id": r.id, "job": r.job_name, "trigger": r.trigger, "status": r.status,
        "started_at": r.started_at.isoformat() if r.started_at else None,
        "finished_at": r.finished_at.isoformat() if r.finished_at else None,
        "items_total": r.items_total, "items_ok": r.items_ok, "items_failed": r.items_failed,
        "error": r.error, "summary": json.loads(r.summary) if r.summary else None,
        "retry_of_run_id": r.retry_of_run_id, "acknowledged": r.acknowledged_at is not None,
    }


@router.get("")
async def list_jobs(db: AsyncSession = Depends(get_db)):
    await sync_jobs(db)
    jobs = (await db.execute(select(Job).order_by(Job.name))).scalars().all()
    out = []
    for j in jobs:
        last = await db.get(JobRun, j.last_run_id) if j.last_run_id else None
        out.append({"name": j.name, "schedule_kind": j.schedule_kind, "schedule_value": j.schedule_value,
                    "enabled": j.enabled, "registered": j.name in REGISTRY,
                    "last_run": run_dict(last) if last else None})
    return out


@router.get("/runs")
async def list_runs(job: str | None = None, limit: int = Query(20, le=100), db: AsyncSession = Depends(get_db)):
    q = select(JobRun).order_by(JobRun.id.desc()).limit(limit)
    if job:
        q = q.where(JobRun.job_name == job)
    return [run_dict(r) for r in (await db.execute(q)).scalars()]


@router.get("/runs/{run_id}")
async def get_run(run_id: int, db: AsyncSession = Depends(get_db)):
    run = await db.get(JobRun, run_id)
    if run is None:
        raise HTTPException(404, "run not found")
    items = (await db.execute(select(JobItem).where(JobItem.run_id == run_id).order_by(JobItem.seq))).scalars().all()
    return {**run_dict(run), "items": [{
        "key": i.key, "label": i.label, "status": i.status, "attempts": i.attempts,
        "last_error": i.last_error, "result": json.loads(i.result) if i.result else None} for i in items]}


class RunNow(BaseModel):
    params: dict = {}


@router.post("/{name}/run", status_code=202, dependencies=[Depends(require_owner)])
async def run_now(name: str, body: RunNow | None = None, db: AsyncSession = Depends(get_db)):
    if name not in REGISTRY:
        raise HTTPException(404, f"unknown job {name}")
    await sync_jobs(db)
    try:
        run = await create_run(db, name, "manual", (body.params if body else {}))
    except RuntimeError as exc:
        raise HTTPException(409, str(exc))
    launch(async_session, run.id)
    return run_dict(run)


@router.post("/runs/{run_id}/retry-failed", status_code=202, dependencies=[Depends(require_owner)])
async def retry_failed(run_id: int, db: AsyncSession = Depends(get_db)):
    try:
        run = await start_retry_run(db, run_id)
    except KeyError:
        raise HTTPException(404, "run not found")
    except (ValueError, RuntimeError) as exc:
        raise HTTPException(409, str(exc))
    source = await db.get(JobRun, run_id)
    source.acknowledged_at = datetime.utcnow()
    await db.commit()
    launch(async_session, run.id)
    return run_dict(run)


@router.post("/runs/{run_id}/acknowledge")
async def acknowledge(run_id: int, db: AsyncSession = Depends(get_db)):
    run = await db.get(JobRun, run_id)
    if run is None:
        raise HTTPException(404, "run not found")
    run.acknowledged_at = datetime.utcnow()
    await db.commit()
    return {"ok": True}


@router.get("/alerts")
async def alerts(db: AsyncSession = Depends(get_db)):
    """Latest unacknowledged problem per job: failed/partial/interrupted runs,
    or a run whose summary carries warnings (e.g. TCGCSV not updated)."""
    runs = (await db.execute(select(JobRun).where(
        JobRun.acknowledged_at.is_(None), JobRun.status != "running").order_by(JobRun.id.desc()).limit(200))).scalars().all()
    seen, out = set(), []
    for r in runs:
        if r.job_name in seen:
            continue
        seen.add(r.job_name)  # only the newest run of each job counts
        summary = json.loads(r.summary) if r.summary else {}
        if r.status in ("failed", "partial", "interrupted") or summary.get("warnings"):
            failed = (await db.execute(select(JobItem).where(
                JobItem.run_id == r.id, JobItem.status == "failed").order_by(JobItem.seq))).scalars().all()
            out.append({**run_dict(r), "failed_items": [
                {"key": i.key, "label": i.label, "error": i.last_error} for i in failed]})
    missing = await _backup_overdue(db)
    if missing and not any(a["job"] == "nightly_backup" for a in out):
        out.append(missing)
    return out


BACKUP_OVERDUE = timedelta(hours=36)


async def _backup_overdue(db: AsyncSession) -> dict | None:
    """E6 R5.4: no successful nightly backup in 36 h is an alert too, even when
    the job never ran (disabled, server off at 04:00, scheduler stuck)."""
    job = await db.get(Job, "nightly_backup")
    if job is None:
        return None
    now = datetime.utcnow()
    last_ok = (await db.execute(select(func.max(JobRun.finished_at)).where(
        JobRun.job_name == "nightly_backup", JobRun.status.in_(("succeeded", "partial"))))).scalar()
    since = last_ok or job.updated_at
    if since is None or now - since < BACKUP_OVERDUE:
        return None
    hours = int((now - since).total_seconds() // 3600)
    return {"id": 0, "job": "nightly_backup", "trigger": "check", "status": "failed", "synthetic": True,
            "started_at": since.isoformat(), "finished_at": None, "items_total": 0, "items_ok": 0, "items_failed": 0,
            "error": (f"El último respaldo correcto fue hace {hours} horas." if last_ok else
                      "Todavía no hay ningún respaldo correcto.") + (" El respaldo nocturno está desactivado." if not job.enabled else ""),
            "summary": None, "retry_of_run_id": None, "acknowledged": False, "failed_items": []}
