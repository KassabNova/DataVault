"""Scanner intake batches (E5 task 9). The review screen (task 11) polls GET /{id}?after=<seq>."""
import json
from pathlib import Path

from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import FileResponse
from pydantic import BaseModel, Field
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import settings
from app.database import get_db
from app.models.card import Card
from app.models.scan_batch import ScanBatch, ScanItem
from app.recognition import intake
from app.security.deps import Actor, actor
from app.services.audit import log_action

router = APIRouter(prefix="/api/v1/scan-batches", tags=["scan"])
CONDITIONS = ("NM", "LP", "MP", "HP", "DMG")
NOT_CARDS = ("blank", "card_back", "unreadable")


class BatchIn(BaseModel):
    game_id: str
    condition: str = "NM"
    language: str = Field("en", max_length=5)
    finish: str = "normal"
    expected_count: int | None = Field(None, ge=1, le=500)
    kind: str = "intake"
    notes: str | None = Field(None, max_length=200)


def _batch(b: ScanBatch, counts: dict | None = None) -> dict:
    return {"id": b.id, "status": b.status, "kind": b.kind, "game_id": b.game_id, "condition": b.condition, "language": b.language,
            "finish": b.finish, "expected_count": b.expected_count, "notes": b.notes,
            "created_at": b.created_at.isoformat() if b.created_at else None, "closed_at": b.closed_at.isoformat() if b.closed_at else None,
            **({"counts": counts} if counts is not None else {})}


async def _item(db, i: ScanItem, b: ScanBatch, names: dict) -> dict:
    cands = json.loads(i.candidates or "[]")
    return {"id": i.id, "seq": i.seq, "original_name": i.original_name, "status": i.status, "decision": i.decision,
            "set_code": i.set_code, "number": i.number, "candidates": [{"card_id": c, "name": names.get(c)} for c in cands],
            "card_id": i.card_id, "card_name": names.get(i.card_id), "condition": i.condition or b.condition,
            "language": i.language or b.language, "finish": i.finish or b.finish, "removed": i.removed, "error": i.error,
            "timings_ms": i.timings_ms, "image_url": f"/api/v1/scan-batches/{b.id}/items/{i.id}/image"}


async def _counts(db, bid: int) -> dict:
    rows = (await db.execute(select(ScanItem.status, ScanItem.removed, ScanItem.decision, func.count())
                             .where(ScanItem.batch_id == bid).group_by(ScanItem.status, ScanItem.removed, ScanItem.decision))).all()
    c = {"files": 0, "cards": 0, "pending": 0, "accept": 0, "review": 0, "problems": 0, "removed": 0}
    for status, removed, decision, n in rows:
        c["files"] += n
        if removed:
            c["removed"] += n
            continue
        if status == "pending":
            c["pending"] += n
        if status == "ok":
            c["cards"] += n          # problems (no card, double feed, odd shape) are counted apart; close rejects them
        if status in ("no_card_detected", "multiple_cards", "bad_shape", "error"):
            c["problems"] += n
        if decision in ("accept", "review"):
            c[decision] += n
    return c


@router.get("")
async def list_batches(db: AsyncSession = Depends(get_db)):
    rows = (await db.execute(select(ScanBatch).order_by(ScanBatch.id.desc()).limit(30))).scalars().all()
    loose = sorted(p.name for p in intake.unassigned().glob("*")) if intake.unassigned().exists() else []
    return {"batches": [_batch(b, await _counts(db, b.id)) for b in rows], "unassigned_files": len(loose),
            "incoming_folder": str(intake.incoming())}


@router.post("", status_code=201)
async def open_batch(body: BatchIn, db: AsyncSession = Depends(get_db), who: Actor = Depends(actor)):
    from app.models.game import Game
    if await db.get(Game, body.game_id) is None:
        raise HTTPException(422, "juego desconocido")
    if body.condition not in CONDITIONS or body.kind not in ("intake", "initial_load") or body.finish not in ("normal", "foil", "etched"):
        raise HTTPException(422, "condición, tipo o acabado inválido")
    if (await db.execute(select(ScanBatch.id).where(ScanBatch.status == "open"))).first():
        raise HTTPException(409, "ya hay un lote abierto; ciérralo o cancélalo antes de empezar otro")
    b = ScanBatch(**body.model_dump(), created_by=who.staff.id if who.staff else None)
    db.add(b)
    await db.flush()
    await log_action(db, "scan_batch", b.id, "open", body.model_dump(), actor=who)
    await db.commit()
    return _batch(b, await _counts(db, b.id))


async def _get(db, bid: int) -> ScanBatch:
    b = await db.get(ScanBatch, bid)
    if b is None:
        raise HTTPException(404, "lote no encontrado")
    return b


@router.get("/{bid}")
async def get_batch(bid: int, after: int = 0, db: AsyncSession = Depends(get_db)):
    """`after=<seq>` returns only newer items plus the ones still pending, for cheap polling."""
    b = await _get(db, bid)
    items = (await db.execute(select(ScanItem).where(ScanItem.batch_id == bid).order_by(ScanItem.seq))).scalars().all()
    if after:
        items = [i for i in items if i.seq > after or i.status == "pending"]
    ids = {c for i in items for c in json.loads(i.candidates or "[]")} | {i.card_id for i in items if i.card_id}
    names = dict((await db.execute(select(Card.id, Card.name_en).where(Card.id.in_(ids)))).all()) if ids else {}
    return {**_batch(b, await _counts(db, bid)), "items": [await _item(db, i, b, names) for i in items]}


class ItemPatch(BaseModel):
    card_id: str | None = None
    condition: str | None = None
    language: str | None = Field(None, max_length=5)
    finish: str | None = None
    removed: bool | None = None


@router.patch("/{bid}/items/{iid}")
async def patch_item(bid: int, iid: int, body: ItemPatch, db: AsyncSession = Depends(get_db)):
    b = await _get(db, bid)
    if b.status != "open":
        raise HTTPException(409, "el lote ya no está abierto")
    i = await db.get(ScanItem, iid)
    if i is None or i.batch_id != bid:
        raise HTTPException(404, "carta no encontrada")
    data = body.model_dump(exclude_unset=True)
    if "card_id" in data and data["card_id"]:
        c = await db.get(Card, data["card_id"])
        if c is None or c.game_id != b.game_id:
            raise HTTPException(422, "esa carta no es de este juego")
        i.decision = "accept"            # staff picked it
    if data.get("condition") and data["condition"] not in CONDITIONS:
        raise HTTPException(422, "condición inválida")
    for k, v in data.items():
        setattr(i, k, v)
    await db.commit()
    want = set(json.loads(i.candidates or "[]")) | {i.card_id}
    names = dict((await db.execute(select(Card.id, Card.name_en).where(Card.id.in_(want)))).all())
    return await _item(db, i, b, names)


@router.post("/{bid}/cancel")
async def cancel_batch(bid: int, db: AsyncSession = Depends(get_db), who: Actor = Depends(actor)):
    b = await _get(db, bid)
    if b.status != "open":
        raise HTTPException(409, "el lote ya no está abierto")
    b.status = "cancelled"
    await log_action(db, "scan_batch", b.id, "cancel", None, actor=who)
    await db.commit()
    return _batch(b, await _counts(db, bid))


@router.get("/{bid}/items/{iid}/image")
async def item_image(bid: int, iid: int, db: AsyncSession = Depends(get_db)):
    i = await db.get(ScanItem, iid)
    if i is None or i.batch_id != bid:
        raise HTTPException(404, "imagen no encontrada")
    p = (settings.data_dir / i.file_path).resolve()
    root = (settings.data_dir / "scans" / "batches").resolve()
    if root not in p.parents or not p.exists():
        raise HTTPException(404, "imagen no encontrada")
    return FileResponse(p)
