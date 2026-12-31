"""Scanner intake batches (E5 task 9). The review screen (task 11) polls GET /{id}?after=<seq>."""
import json
from pathlib import Path

from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile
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
from app.services.skus import FINISHES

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
            "timings_ms": i.timings_ms, "image_score": i.image_score, "reasons": json.loads(i.reasons or "[]"), "image_url": f"/api/v1/scan-batches/{b.id}/items/{i.id}/image"}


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


@router.post("/identify")
async def identify(image: UploadFile = File(...), game_id: str = Form(...), db: AsyncSession = Depends(get_db)):
    """One image → decision and candidates, the same pipeline as the batch intake (R4.4). Nothing is stored."""
    import asyncio
    import tempfile
    from app.recognition import code
    from app.recognition.service import decide, image_scores, recognize_file
    from app.settings_registry import get_setting
    data = await image.read(20_000_000)
    with tempfile.NamedTemporaryFile(suffix=Path(image.filename or "x.jpg").suffix or ".jpg") as f:
        f.write(data)
        f.flush()
        res = await asyncio.to_thread(recognize_file, Path(f.name), game_id)
    out = {"status": res["status"], "error": res.get("error"), "ms": res.get("ms")}
    read = res.get("read")
    if read is None:
        return {**out, "decision": "review" if res["status"] == "ok" else None, "candidates": []}
    ids = await code.lookup(db, read)
    urls = dict((await db.execute(select(Card.id, func.coalesce(Card.local_normal, Card.image_url_large, Card.image_url_normal)).where(Card.id.in_(ids)))).all()) if ids else {}
    scores = await asyncio.to_thread(image_scores, res["card"], game_id, [(c, urls.get(c)) for c in ids]) if ids else {}
    decision, chosen, reasons = decide(read.found, ids, scores, float(await get_setting(db, "recognition_image_min")),
                                       float(await get_setting(db, "recognition_image_margin")))
    names = dict((await db.execute(select(Card.id, Card.name_en).where(Card.id.in_(ids)))).all()) if ids else {}
    return {**out, "decision": decision, "card_id": chosen, "reasons": reasons,
            "code": {"set": read.set_code, "number": read.number, "total": read.total, "language": read.language},
            "candidates": [{"card_id": c, "name": names.get(c), "image_score": scores.get(c)} for c in sorted(ids, key=lambda c: -(scores.get(c) or 0))]}


@router.get("/progress")
async def progress(db: AsyncSession = Depends(get_db)):
    """E5 task 15: how the initial load (and weekly intake) is going, and how much still needs filing."""
    import math
    from app.models.location import Location, LocationStock
    from app.recognition import calibration
    from app.settings_registry import get_setting
    out = {}
    for kind in ("initial_load", "intake"):
        rows = (await db.execute(select(ScanBatch.status, func.count()).where(ScanBatch.kind == kind).group_by(ScanBatch.status))).all()
        st = dict(rows)
        cards = (await db.execute(select(func.count()).select_from(ScanItem).join(ScanBatch, ScanBatch.id == ScanItem.batch_id)
                                  .where(ScanBatch.kind == kind, ScanBatch.status == "committed", ScanItem.status == "ok",
                                         ScanItem.removed.is_(False)))).scalar() or 0
        by_game = dict((await db.execute(select(ScanBatch.game_id, func.count()).select_from(ScanItem).join(ScanBatch, ScanBatch.id == ScanItem.batch_id)
                                         .where(ScanBatch.kind == kind, ScanBatch.status == "committed", ScanItem.status == "ok",
                                                ScanItem.removed.is_(False)).group_by(ScanBatch.game_id))).all())
        out[kind] = {"committed": st.get("committed", 0), "rejected": st.get("rejected", 0), "cancelled": st.get("cancelled", 0),
                     "cards": cards, "by_game": by_game}
    sin = (await db.execute(select(func.coalesce(func.sum(LocationStock.qty), 0)).join(Location, Location.id == LocationStock.location_id)
                            .where(Location.kind == "holding"))).scalar() or 0
    filed = (await db.execute(select(func.coalesce(func.sum(LocationStock.qty), 0)).join(Location, Location.id == LocationStock.location_id)
                              .where(Location.kind != "holding"))).scalar() or 0
    cap = int(await get_setting(db, "stack_capacity"))
    stacks = (await db.execute(select(func.count()).select_from(Location).where(Location.kind == "stack", Location.active.is_(True)))).scalar() or 0
    drawers = (await db.execute(select(func.count()).select_from(Location).where(Location.kind == "drawer", Location.active.is_(True)))).scalar() or 0
    out.update({"unfiled": int(sin), "filed": int(filed), "stacks": stacks, "drawers": drawers,
                "stacks_needed_for_unfiled": math.ceil(sin / cap) if cap else 0, "stack_capacity": cap,
                "drawer_capacity": int(await get_setting(db, "drawer_capacity")),
                "calibration": await calibration.counts(db), "calibration_target": calibration.TARGET})
    return out


# ---- calibration set: list and delete (E5 task 1) -------------------------------------------------

@router.get("/calibration")
async def list_calibration(game: str | None = None, limit: int = 200, db: AsyncSession = Depends(get_db)):
    from app.models.scan_batch import CalibrationSample
    q = select(CalibrationSample).order_by(CalibrationSample.id.desc()).limit(min(limit, 1000))
    if game:
        q = q.where(CalibrationSample.game_id == game)
    rows = (await db.execute(q)).scalars().all()
    names = dict((await db.execute(select(Card.id, Card.name_en).where(Card.id.in_({r.card_id for r in rows})))).all()) if rows else {}
    return [{"id": r.id, "game_id": r.game_id, "card_id": r.card_id, "card_name": names.get(r.card_id), "source": r.source,
             "file": r.image_path, "created_at": r.created_at.isoformat() if r.created_at else None,
             "image_url": f"/api/v1/scan-batches/calibration/{r.id}/image"} for r in rows]


@router.get("/calibration/{sid}/image")
async def calibration_image(sid: int, db: AsyncSession = Depends(get_db)):
    from app.models.scan_batch import CalibrationSample
    r = await db.get(CalibrationSample, sid)
    p = (settings.data_dir / r.image_path).resolve() if r else None
    root = (settings.data_dir / "recognition" / "calibration").resolve()
    if p is None or root not in p.parents or not p.exists():
        raise HTTPException(404, "imagen no encontrada")
    return FileResponse(p)


@router.delete("/calibration/{sid}")
async def delete_calibration(sid: int, db: AsyncSession = Depends(get_db), who: Actor = Depends(actor)):
    """Remove a wrongly labeled sample (row and its copied file)."""
    from app.models.scan_batch import CalibrationSample
    from app.recognition import calibration
    r = await db.get(CalibrationSample, sid)
    if r is None:
        raise HTTPException(404, "muestra no encontrada")
    p = (settings.data_dir / r.image_path).resolve()
    if (settings.data_dir / "recognition" / "calibration").resolve() in p.parents:
        p.unlink(missing_ok=True)
    await log_action(db, "calibration_sample", r.id, "delete", {"card_id": r.card_id, "file": r.image_path}, actor=who)
    await db.delete(r)
    await db.commit()
    return {"deleted": sid, "counts": await calibration.counts(db)}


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
    if body.condition not in CONDITIONS or body.kind not in ("intake", "initial_load") or body.finish not in FINISHES:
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


@router.post("/{bid}/items/{iid}/label")
async def label_item(bid: int, iid: int, db: AsyncSession = Depends(get_db)):
    """«Guardar para calibración»: keep this scan with its (chosen) card in the calibration set."""
    from app.recognition import calibration
    b = await _get(db, bid)
    i = await db.get(ScanItem, iid)
    if i is None or i.batch_id != bid:
        raise HTTPException(404, "carta no encontrada")
    s = await calibration.add_from_item(db, i, b, "review")
    if s is None:
        raise HTTPException(409, "elige la carta antes de guardarla para calibración")
    await db.commit()
    return {"id": s.id, "card_id": s.card_id, "counts": await calibration.counts(db)}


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


# ---- close and commit (E5 task 11, R6.4–R6.6) ----------------------------------------------------

PROBLEMS = ("no_card_detected", "multiple_cards", "bad_shape", "error")


async def _checks(db, b: ScanBatch) -> list[str]:
    items = (await db.execute(select(ScanItem).where(ScanItem.batch_id == b.id))).scalars().all()
    out = []
    if any(i.status == "pending" for i in items):
        out.append("todavía hay cartas reconociéndose")
    bad = [i.seq for i in items if not i.removed and i.status in PROBLEMS]
    if bad:
        out.append(f"imágenes con problema (doble alimentación, sin carta o forma rara): #{', #'.join(map(str, bad[:10]))}")
    missing = [i.seq for i in items if not i.removed and i.status == "ok" and not i.card_id]
    if missing:
        out.append(f"cartas sin elegir: #{', #'.join(map(str, missing[:10]))}")
    scanned = sum(1 for i in items if i.status == "ok" or (i.removed and i.status in PROBLEMS))
    if b.expected_count and scanned != b.expected_count:
        out.append(f"se cargaron {b.expected_count} cartas y se escanearon {scanned}")
    return out


class CloseIn(BaseModel):
    reject: bool = False     # with problems: give up on the pile (exception tray)


@router.post("/{bid}/close")
async def close_batch(bid: int, body: CloseIn, db: AsyncSession = Depends(get_db), who: Actor = Depends(actor)):
    b = await _get(db, bid)
    if b.status != "open":
        raise HTTPException(409, "el lote ya no está abierto")
    problems = await _checks(db, b)
    if problems and not body.reject:
        raise HTTPException(409, {"problems": problems})
    from datetime import datetime
    b.status, b.closed_at = ("rejected" if problems else "closed"), datetime.utcnow()
    await log_action(db, "scan_batch", b.id, b.status, {"problems": problems}, actor=who)
    await db.commit()
    return {**_batch(b, await _counts(db, bid)), "problems": problems}


@router.post("/{bid}/reopen")
async def reopen_batch(bid: int, db: AsyncSession = Depends(get_db)):
    b = await _get(db, bid)
    if b.status != "closed":
        raise HTTPException(409, "solo se reabre un lote cerrado sin confirmar")
    if (await db.execute(select(ScanBatch.id).where(ScanBatch.status == "open"))).first():
        raise HTTPException(409, "ya hay otro lote abierto")
    b.status, b.closed_at = "open", None
    await db.commit()
    return _batch(b, await _counts(db, bid))


class CommitIn(BaseModel):
    calibration: bool = False   # also keep every card of this batch in the calibration set (after a careful review)


@router.post("/{bid}/commit")
async def commit_batch(bid: int, body: CommitIn | None = None, db: AsyncSession = Depends(get_db), who: Actor = Depends(actor)):
    """One transaction: each card becomes stock of its single SKU (card + condition + language + finish),
    placed in «Sin ubicar»; new SKUs get the suggested price. Filing into stacks is «Acomodar» in Ubicaciones."""
    from app.services import skus as sku_svc
    b = await _get(db, bid)
    if b.status != "closed":
        raise HTTPException(409, "cierra el lote antes de confirmar")
    items = (await db.execute(select(ScanItem).where(ScanItem.batch_id == bid, ScanItem.removed.is_(False),
                                                     ScanItem.status == "ok"))).scalars().all()
    groups: dict[tuple, int] = {}
    for i in items:
        k = (i.card_id, i.condition or b.condition, i.language or b.language, i.finish or b.finish)
        groups[k] = groups.get(k, 0) + 1
    unpriced = 0
    try:
        for (card_id, cond, lang, fin), qty in groups.items():
            sku = await sku_svc.add_single_stock(db, card_id, qty, condition=cond, language=lang, finish=fin,
                                                 ref_type="scan_batch", ref_id=b.id)
            if sku.shelf_price_cents is None:
                try:
                    sug = await sku_svc.price_suggestion(db, sku)
                except sku_svc.SkuError:
                    sug = {}
                if sug.get("available") and sug.get("shelf_price_cents"):
                    sku.shelf_price_cents = sug["shelf_price_cents"]
                else:
                    unpriced += 1
        labeled = 0
        if body and body.calibration:
            from app.recognition import calibration
            for i in items:
                labeled += (await calibration.add_from_item(db, i, b, "batch")) is not None
        b.status = "committed"
        await log_action(db, "scan_batch", b.id, "commit", {"cards": len(items), "skus": len(groups), "unpriced": unpriced}, actor=who)
        await db.commit()
    except Exception as exc:
        await db.rollback()
        raise HTTPException(409, f"no se pudo confirmar; nada cambió: {exc}")
    return {"cards": len(items), "skus": len(groups), "unpriced": unpriced, "labeled": labeled}
