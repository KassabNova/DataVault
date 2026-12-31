"""E7 R8: the image mirror's status and controls. Staff can look; only the owner changes anything."""
from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, Field
from sqlalchemy.ext.asyncio import AsyncSession

from app.database import async_session, get_db
from app.images import fetcher, maintenance, status
from app.images.paths import SHA_RE
from app.images.sources import SOURCES
from app.security.deps import Actor, actor, require_owner
from app.services.audit import log_action

router = APIRouter(prefix="/api/v1/images", tags=["images"])


@router.get("/status")
async def get_status(db: AsyncSession = Depends(get_db)):
    return await status.summary(db)


@router.get("/failures")
async def get_failures(source: str | None = None, state: str = Query("failed", pattern="^(failed|source_gone)$"),
                       limit: int = Query(200, ge=1, le=1000), db: AsyncSession = Depends(get_db)):
    return await status.failures(db, source, (state,), limit)


class SourceIn(BaseModel):
    source: str | None = None


@router.post("/retry-failed", dependencies=[Depends(require_owner)])
async def retry_failed(body: SourceIn | None = None, db: AsyncSession = Depends(get_db), who: Actor = Depends(actor)):
    src = body.source if body else None
    if src and src not in SOURCES:
        raise HTTPException(422, "fuente desconocida")
    n = await status.retry_failed(db, src)
    await log_action(db, "image_mirror", 0, "retry_failed", {"source": src, "assets": n}, actor=who)
    await db.commit()
    return {"reset": n}


@router.post("/pause", dependencies=[Depends(require_owner)])
async def pause(db: AsyncSession = Depends(get_db), who: Actor = Depends(actor)):
    await fetcher.set_paused(db, True, actor=getattr(getattr(who, "staff", None), "name", "staff"))
    await db.commit()
    return {"paused": True}


@router.post("/resume", dependencies=[Depends(require_owner)])
async def resume(db: AsyncSession = Depends(get_db), who: Actor = Depends(actor)):
    await fetcher.set_paused(db, False, actor=getattr(getattr(who, "staff", None), "name", "staff"))
    await db.commit()
    return {"paused": False}


@router.post("/plan", dependencies=[Depends(require_owner)])
async def plan_now(db: AsyncSession = Depends(get_db)):
    from app.jobs.runner import create_run
    from app.jobs.scheduler import launch
    run = await create_run(db, "image_mirror_plan", "manual", {})
    await db.commit()
    launch(async_session, run.id)
    return {"run_id": run.id}


class PlaceholderIn(BaseModel):
    source: str
    sha256: str = Field(min_length=64, max_length=64)
    note: str | None = Field(None, max_length=200)


@router.post("/placeholders", dependencies=[Depends(require_owner)])
async def confirm_placeholder(body: PlaceholderIn, db: AsyncSession = Depends(get_db), who: Actor = Depends(actor)):
    if body.source not in SOURCES or not SHA_RE.match(body.sha256):
        raise HTTPException(422, "fuente o sha256 no válidos")
    n = await maintenance.confirm_placeholder(db, body.source, body.sha256, body.note)
    await log_action(db, "image_mirror", 0, "placeholder", {"source": body.source, "sha256": body.sha256, "assets": n}, actor=who)
    await db.commit()
    return {"assets_reset": n}
