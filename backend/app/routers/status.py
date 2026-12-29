"""System page and activity log (E6 R7, R8)."""
import json
import os
import shutil
from datetime import date, datetime

from fastapi import APIRouter, Depends, Query
from sqlalchemy import func, select, text
from sqlalchemy.ext.asyncio import AsyncSession

from app import backup
from app.config import settings
from app.database import engine, get_db
from app.models.account import StaffUser
from app.models.audit import AuditLog
from app.models.catalog import TcgcsvFile
from app.models.game import Game
from app.models.job import Job, JobItem, JobRun
from app.routers.jobs import _backup_overdue, run_dict
from app.store_time import day_bounds_utc

router = APIRouter(prefix="/api/v1/system", tags=["system"])          # staff
admin_router = APIRouter(prefix="/api/v1/admin", tags=["system"])     # owner


def _disk(path) -> dict | None:
    try:
        u = shutil.disk_usage(path)
    except (OSError, TypeError):
        return None
    return {"path": str(path), "total_bytes": u.total, "free_bytes": u.free, "used_pct": round(100 * u.used / u.total, 1)}


@router.get("/status")
async def status(db: AsyncSession = Depends(get_db)):
    """Everything the owner checks when something seems off, in one call."""
    db_path = backup.db_file()
    db_bytes = sum(p.stat().st_size for p in (db_path, db_path.with_name(db_path.name + "-wal")) if p.exists())
    sqlite_version = None
    async with engine.connect() as conn:
        sqlite_version = (await conn.exec_driver_sql("select sqlite_version()")).scalar()

    jobs = []
    for j in (await db.execute(select(Job).order_by(Job.name))).scalars():
        last = await db.get(JobRun, j.last_run_id) if j.last_run_id else None
        jobs.append({"name": j.name, "enabled": j.enabled, "schedule_kind": j.schedule_kind,
                     "schedule_value": j.schedule_value, "last_run": run_dict(last) if last else None})
    failed_items = (await db.execute(select(func.count()).select_from(JobItem).join(JobRun, JobRun.id == JobItem.run_id)
                                     .where(JobItem.status == "failed", JobRun.acknowledged_at.is_(None)))).scalar_one()
    tcgcsv = []
    for g in (await db.execute(select(Game).where(Game.enabled.is_(True)).order_by(Game.name))).scalars():
        f = await db.get(TcgcsvFile, (g.id, 0))
        tcgcsv.append({"game_id": g.id, "name": g.name, "data_date": (f.data_date or "")[:10] or None if f else None,
                       "status": f.last_status if f else None})

    backup_dir = settings.backup_dir
    try:
        backup.check_target(backup_dir, settings.data_dir, settings.backup_allow_same_device)
        backup_problem = None
    except backup.BackupError as exc:
        backup_problem = str(exc)
    overdue = await _backup_overdue(db)
    return {
        "version": os.environ.get("GIT_COMMIT", "dev"), "env": settings.env, "now": datetime.utcnow().isoformat(),
        "database": {"path": str(db_path), "bytes": db_bytes, "sqlite": sqlite_version,
                     "revision": (await db.execute(text("select version_num from alembic_version"))).scalar()},
        "disks": {"data": _disk(settings.data_dir), "backup": _disk(backup_dir) if backup_dir else None},
        "backup": {"dir": str(backup_dir) if backup_dir else None, "problem": backup_problem,
                   "last": backup.read_last(backup_dir), "overdue": overdue["error"] if overdue else None},
        "jobs": jobs, "failed_items": failed_items, "tcgcsv": tcgcsv,
        "image_mirror": None,  # E7
    }


@admin_router.get("/audit-log")
async def audit_log(staff_id: int | None = None, entity: str | None = None, action: str | None = None,
                    start: date | None = None, end: date | None = None, q: str | None = None,
                    page: int = Query(1, ge=1), per_page: int = Query(50, ge=1, le=200), db: AsyncSession = Depends(get_db)):
    """Who changed what and when (R8). Days are store-local and inclusive."""
    query = select(AuditLog)
    if staff_id:
        query = query.where(AuditLog.staff_user_id == staff_id)
    if entity:
        query = query.where(AuditLog.entity_type == entity)
    if action:
        query = query.where(AuditLog.action == action)
    if start:
        query = query.where(AuditLog.created_at >= day_bounds_utc(start)[0])
    if end:
        query = query.where(AuditLog.created_at < day_bounds_utc(end)[1])
    if q and q.strip():
        term = q.strip()
        cond = AuditLog.changes.ilike(f"%{term}%") | AuditLog.user.ilike(f"%{term}%")
        if term.isdigit():
            cond = cond | (AuditLog.entity_id == int(term))
        query = query.where(cond)
    total = (await db.execute(select(func.count()).select_from(query.subquery()))).scalar_one()
    rows = (await db.execute(query.order_by(AuditLog.id.desc()).offset((page - 1) * per_page).limit(per_page))).scalars().all()
    names = dict((await db.execute(select(StaffUser.id, StaffUser.name).where(
        StaffUser.id.in_({r.staff_user_id for r in rows if r.staff_user_id})))).all())
    entities = [e for (e,) in (await db.execute(select(AuditLog.entity_type).distinct().order_by(AuditLog.entity_type))).all()]
    staff = [{"id": i, "name": n} for i, n in (await db.execute(select(StaffUser.id, StaffUser.name).order_by(StaffUser.name))).all()]

    def changes(raw):
        try:
            return json.loads(raw) if raw else None
        except ValueError:
            return raw
    return {"total": total, "page": page, "entities": entities, "staff": staff, "items": [{
        "id": r.id, "entity_type": r.entity_type, "entity_id": r.entity_id, "action": r.action, "changes": changes(r.changes),
        "user": r.user, "staff_user_id": r.staff_user_id, "staff_name": names.get(r.staff_user_id), "ip": r.ip,
        "created_at": r.created_at.isoformat() if r.created_at else None} for r in rows]}
