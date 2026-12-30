from typing import Any

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from sqlalchemy.ext.asyncio import AsyncSession

from app.database import get_db
from app.security.deps import Actor, actor
from app.services.audit import log_action
from app.settings_registry import SettingError, list_settings, set_setting

router = APIRouter(prefix="/api/v1/admin/settings", tags=["settings"])  # owner (mounted in main)


class SettingUpdate(BaseModel):
    value: Any


@router.get("")
async def get_settings(db: AsyncSession = Depends(get_db)):
    return await list_settings(db)


@router.get("/usd_to_mxn/history")
async def rate_history(db: AsyncSession = Depends(get_db)):
    """Every change of the exchange rate, newest first (from the audit log)."""
    import json
    from sqlalchemy import select
    from app.models.audit import AuditLog
    rows = (await db.execute(select(AuditLog).where(AuditLog.entity_type == "setting", AuditLog.action == "update",
                                                    AuditLog.changes.like('%"usd_to_mxn"%')).order_by(AuditLog.id.desc()).limit(50))).scalars()
    out = []
    for r in rows:
        c = json.loads(r.changes or "{}")
        if c.get("key") == "usd_to_mxn":
            out.append({"at": r.created_at.isoformat() if r.created_at else None, "by": r.user, "old": c.get("old"), "new": c.get("new")})
    return out


@router.get("/usd_to_mxn/impact")
async def rate_impact(rate: float, db: AsyncSession = Depends(get_db)):
    from app.services import price_check
    if not 1 <= rate <= 100:
        raise HTTPException(422, "el tipo de cambio va de 1 a 100")
    return await price_check.rate_impact(db, rate)


@router.patch("/{key}")
async def update_setting(key: str, body: SettingUpdate, db: AsyncSession = Depends(get_db),
                         who: Actor = Depends(actor)):
    try:
        old, new = await set_setting(db, key, body.value, actor=who.label)
    except SettingError as exc:
        status = 404 if str(exc).startswith("unknown setting") else 422
        raise HTTPException(status, str(exc))
    if old != new:
        await log_action(db, "setting", 0, "update", {"key": key, "old": old, "new": new}, actor=who)
    await db.commit()
    return next(s for s in await list_settings(db) if s["key"] == key)
