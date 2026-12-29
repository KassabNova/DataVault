from typing import Any

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from sqlalchemy.ext.asyncio import AsyncSession

from app.database import get_db
from app.security.deps import Actor, actor
from app.services.audit import log_action
from app.settings_registry import SettingError, list_settings, set_setting

# Staff/owner protection is added with E0 task 7 (route split).
router = APIRouter(prefix="/api/v1/settings", tags=["settings"])


class SettingUpdate(BaseModel):
    value: Any


@router.get("")
async def get_settings(db: AsyncSession = Depends(get_db)):
    return await list_settings(db)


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
