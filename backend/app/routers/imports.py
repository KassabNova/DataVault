"""CSV inventory import (E6 R3): upload → preview → resolve → confirm. Staff."""
import json
from datetime import datetime

from fastapi import APIRouter, Depends, File, HTTPException, UploadFile
from fastapi.responses import Response
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.database import get_db
from app.imports import csv_inventory as svc
from app.models.account import StaffUser
from app.models.card import Card
from app.models.ops import ImportBatch
from app.security.deps import Actor, actor, require_staff
from app.services import inventory
from app.services.audit import log_action
from app.services.skus import add_single_stock, price_suggestion

router = APIRouter(prefix="/api/v1/imports", tags=["imports"])
MAX_BYTES = 5 * 1024 * 1024


def _counts(rows: list[dict]) -> dict:
    out: dict[str, int] = {}
    for r in rows:
        out[r["status"]] = out.get(r["status"], 0) + 1
    out["units"] = sum(r["quantity"] or 0 for r in rows if r["status"] == "matched")
    return out


def _out(b: ImportBatch) -> dict:
    rows = json.loads(b.rows)
    return {"id": b.id, "filename": b.filename, "format": b.format, "format_label": svc.LABELS.get(b.format, b.format),
            "status": b.status, "counts": _counts(rows), "summary": json.loads(b.summary) if b.summary else None,
            "created_at": b.created_at.isoformat() if b.created_at else None,
            "rows": [{k: v for k, v in r.items() if k != "raw"} for r in rows]}


async def _get(db, batch_id: int) -> ImportBatch:
    b = await db.get(ImportBatch, batch_id)
    if b is None:
        raise HTTPException(404, "importación no encontrada")
    return b


@router.post("", status_code=201)
async def upload(file: UploadFile = File(...), db: AsyncSession = Depends(get_db), staff: StaffUser = Depends(require_staff)):
    data = await file.read(MAX_BYTES + 1)
    if len(data) > MAX_BYTES:
        raise HTTPException(413, "el archivo pasa de 5 MB")
    try:
        text = data.decode("utf-8-sig")
    except UnicodeDecodeError:
        text = data.decode("latin-1")
    try:
        fmt, rows = svc.parse(text)
    except svc.CsvImportError as exc:
        raise HTTPException(422, str(exc))
    rows = await svc.resolve(db, rows)
    b = ImportBatch(filename=file.filename or "inventario.csv", format=fmt, status="preview", rows=json.dumps(rows),
                    created_by=staff.id)
    db.add(b)
    await db.commit()
    return _out(b)


@router.get("")
async def list_batches(db: AsyncSession = Depends(get_db)):
    rows = (await db.execute(select(ImportBatch).order_by(ImportBatch.id.desc()).limit(50))).scalars().all()
    out = []
    for b in rows:
        d = _out(b)
        d.pop("rows")
        out.append(d)
    return out


@router.get("/{batch_id}")
async def get_batch(batch_id: int, db: AsyncSession = Depends(get_db)):
    return _out(await _get(db, batch_id))


class RowFix(BaseModel):
    card_id: str | None = None   # pick a candidate (or any card)
    skip: bool = False
    condition: str | None = None
    finish: str | None = None
    quantity: int | None = None


@router.patch("/{batch_id}/rows/{line}")
async def fix_row(batch_id: int, line: int, body: RowFix, db: AsyncSession = Depends(get_db)):
    b = await _get(db, batch_id)
    if b.status != "preview":
        raise HTTPException(409, "esta importación ya se aplicó o se canceló")
    rows = json.loads(b.rows)
    row = next((r for r in rows if r["line"] == line), None)
    if row is None:
        raise HTTPException(404, "fila no encontrada")
    if body.skip:
        row["status"] = "skipped"
    if body.quantity is not None:
        if body.quantity < 1:
            raise HTTPException(422, "cantidad inválida")
        row["quantity"] = body.quantity
    if body.condition:
        row["condition"] = body.condition.upper()
    if body.finish:
        row["finish"] = body.finish
    if body.card_id:
        card = await db.get(Card, body.card_id)
        if card is None:
            raise HTTPException(404, "Card not found")
        row.update(status="matched", card_id=card.id, match=svc._card(card), error=None)
    elif not body.skip and row["status"] == "skipped":
        row["status"] = "matched" if row.get("card_id") or row.get("sku_id") else ("ambiguous" if row.get("candidates") else "unmatched")
    b.rows = json.dumps(rows)
    await db.commit()
    return _out(b)


@router.post("/{batch_id}/confirm")
async def confirm(batch_id: int, db: AsyncSession = Depends(get_db), staff: StaffUser = Depends(require_staff),
                  who: Actor = Depends(actor)):
    """Adds every matched row in one transaction; the rest stay out and can be
    downloaded with /skipped.csv."""
    b = await _get(db, batch_id)
    if b.status != "preview":
        raise HTTPException(409, "esta importación ya se aplicó o se canceló")
    rows = json.loads(b.rows)
    matched = [r for r in rows if r["status"] == "matched"]
    if not matched:
        raise HTTPException(409, "no hay filas listas para importar")
    units, skus = 0, set()
    try:
        for r in matched:
            if r["kind"] == "sku":
                await inventory.apply(db, r["sku_id"], r["quantity"], "import", unit_cost_cents=r.get("cost_cents"),
                                      ref_type="import_batch", ref_id=b.id, staff_user_id=staff.id)
                sku_id = r["sku_id"]
            else:
                sku = await add_single_stock(db, r["card_id"], r["quantity"], condition=r["condition"], language=r["language"],
                                             finish=r["finish"], unit_cost_cents=r.get("cost_cents"),
                                             shelf_price_cents=r.get("price_cents"), reason="import",
                                             ref_type="import_batch", ref_id=b.id)
                if sku.shelf_price_cents is None:
                    sug = await price_suggestion(db, sku)
                    if sug["available"]:
                        sku.shelf_price_cents = sug["shelf_price_cents"]
                sku_id = sku.id
            r["status"], r["sku_id"] = "imported", sku_id
            units += r["quantity"]
            skus.add(sku_id)
    except inventory.InventoryError as exc:
        await db.rollback()
        raise HTTPException(409, f"fila {r['line']}: {exc}")
    summary = {"imported_rows": len(matched), "units": units, "skus": len(skus), "skipped_rows": len(rows) - len(matched)}
    b.rows, b.status, b.summary, b.confirmed_at = json.dumps(rows), "confirmed", json.dumps(summary), datetime.utcnow()
    await log_action(db, "import_batch", b.id, "confirm", summary, actor=who)
    await db.commit()
    return _out(b)


@router.post("/{batch_id}/cancel")
async def cancel(batch_id: int, db: AsyncSession = Depends(get_db)):
    b = await _get(db, batch_id)
    if b.status != "preview":
        raise HTTPException(409, "esta importación ya se aplicó o se canceló")
    b.status = "cancelled"
    await db.commit()
    return _out(b)


@router.get("/{batch_id}/skipped.csv")
async def skipped(batch_id: int, db: AsyncSession = Depends(get_db)):
    b = await _get(db, batch_id)
    return Response("\ufeff" + svc.skipped_csv(json.loads(b.rows)), media_type="text/csv; charset=utf-8",
                    headers={"Content-Disposition": f'attachment; filename="omitidas-{b.id}.csv"'})


TEMPLATES = {
    "cartas": "game,set,number,name,condition,language,finish,quantity,price,cost\n"
              "riftbound,origins,001,,NM,en,normal,4,25,10\nmtg,blb,,Lightning Bolt,LP,en,foil,1,,\n",
    "producto": "barcode,quantity,cost,price\n0630509000000,6,1400,1899\n",
}


@router.get("/templates/{name}.csv")
async def template(name: str):
    if name not in TEMPLATES:
        raise HTTPException(404, "plantilla no encontrada")
    return Response("\ufeff" + TEMPLATES[name], media_type="text/csv; charset=utf-8",
                    headers={"Content-Disposition": f'attachment; filename="plantilla-{name}.csv"'})
