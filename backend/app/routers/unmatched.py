"""«Emparejar»: review TCGCSV singles that have no catalog card (MTG), match or ignore them. Owner only."""
from pathlib import Path

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.catalog import unmatched
from app.config import settings
from app.database import get_db
from app.models.account import StaffUser
from app.models.catalog import TcgcsvUnmatched
from app.models.game import CardSet
from app.security.deps import require_staff

router = APIRouter(prefix="/api/v1/admin/unmatched", tags=["catalog"])  # owner (mounted in main)

PAGE = 50


def _row(r: TcgcsvUnmatched, set_name: str | None) -> dict:
    return {"tcgplayer_id": r.tcgplayer_id, "group_id": r.group_id, "set_id": r.set_id, "set_name": set_name,
            "name": r.name, "number": r.number, "rarity": r.rarity, "image": r.image_url, "kind": r.kind,
            "status": r.status, "card_id": r.card_id, "etched": r.etched, "decided_by": r.decided_by,
            "decided_at": r.decided_at.isoformat() if r.decided_at else None,
            "tcgplayer_url": f"https://www.tcgplayer.com/product/{r.tcgplayer_id}"}


@router.get("")
async def list_unmatched(game: str = "mtg", kind: str = "other", status: str = "open", q: str | None = None,
                         page: int = 1, db: AsyncSession = Depends(get_db)):
    base = select(TcgcsvUnmatched, CardSet.name).outerjoin(CardSet, CardSet.id == TcgcsvUnmatched.set_id).where(
        TcgcsvUnmatched.game_id == game)
    if kind != "all":
        base = base.where(TcgcsvUnmatched.kind == kind)
    if status != "all":
        base = base.where(TcgcsvUnmatched.status == status)
    if q:
        base = base.where(TcgcsvUnmatched.name.ilike(f"%{q.strip()}%"))
    total = (await db.execute(select(func.count()).select_from(base.subquery()))).scalar()
    rows = (await db.execute(base.order_by(TcgcsvUnmatched.set_id.is_(None), CardSet.name, TcgcsvUnmatched.name)
                             .offset((max(page, 1) - 1) * PAGE).limit(PAGE))).all()
    items = []
    for r, sn in rows:
        d = _row(r, sn)
        d["candidates"] = await unmatched.candidates(db, r) if r.status == "open" else []
        items.append(d)
    return {"items": items, "total": total, "page": page, "page_size": PAGE, "counts": await unmatched.counts(db, game)}


@router.post("/rebuild")
async def rebuild(game: str = "mtg", db: AsyncSession = Depends(get_db)):
    out = await unmatched.rebuild(db, game, Path(settings.data_dir) / "tcgcsv" / "current" / game)
    await db.commit()
    return out


class MatchIn(BaseModel):
    card_id: str
    etched: bool = False


@router.post("/{pid}/match")
async def match(pid: int, body: MatchIn, db: AsyncSession = Depends(get_db), staff: StaffUser = Depends(require_staff)):
    try:
        r = await unmatched.match(db, pid, body.card_id, body.etched, staff.name)
    except LookupError:
        raise HTTPException(404, "no encontrado")
    except unmatched.Conflict as e:
        raise HTTPException(409, str(e))
    await db.commit()
    return _row(r, None)


class StatusIn(BaseModel):
    status: str


@router.post("/{pid}/status")
async def set_status(pid: int, body: StatusIn, db: AsyncSession = Depends(get_db), staff: StaffUser = Depends(require_staff)):
    if body.status not in ("open", "ignored"):
        raise HTTPException(422, "status: open | ignored")
    try:
        r = await unmatched.set_status(db, pid, body.status, staff.name)
    except LookupError:
        raise HTTPException(404, "no encontrado")
    await db.commit()
    return _row(r, None)
