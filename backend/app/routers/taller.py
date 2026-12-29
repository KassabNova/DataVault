"""Taller (E8 R7): 3D-printed inserts, organizers and parts, and custom requests.

Public: the catalog. Customer (logged in): send a request with up to 4 photos, see own
requests and photos, accept or decline a quote. Staff: inbox, photos, quote or reject.
An accepted quote becomes an online order with one line on a per-request SKU (untracked,
not listed online), so it is picked up and paid through the normal Pedidos → Caja flow."""
from __future__ import annotations

import json
import re
import secrets
from datetime import timedelta

from fastapi import APIRouter, Depends, File, Form, HTTPException, Query, UploadFile
from fastapi.responses import FileResponse
from pydantic import BaseModel, Field
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app import email
from app.catalog.games import enabled_game_ids
from app.config import settings
from app.database import get_db
from app.models.customer import Customer
from app.models.order import Order
from app.models.sku import OrderLine, Sku, TallerRequest
from app.money import from_cents
from app.security.deps import Actor, actor, require_customer
from app.services.audit import log_action
from app.store_time import today

public_router = APIRouter(prefix="/api/v1/public/taller", tags=["taller"])
router = APIRouter(prefix="/api/v1/taller", tags=["taller"])

SUBTYPES = ("inserto", "organizador", "pieza")
MAX_PHOTOS, MAX_BYTES = 4, 6 * 1024 * 1024
_MAGIC = ((b"\xff\xd8\xff", "jpg"), (b"\x89PNG\r\n\x1a\n", "png"))
_NAME = re.compile(r"^[0-9a-f]{32}\.(jpg|png|webp)$")
OPEN = ("new", "quoted")


def _photo_dir(rid: int):
    return settings.data_dir / "taller" / str(rid)


def _kind(head: bytes) -> str | None:
    for magic, ext in _MAGIC:
        if head.startswith(magic):
            return ext
    if head[:4] == b"RIFF" and head[8:12] == b"WEBP":
        return "webp"
    return None


def _item(s: Sku, image: str | None = None) -> dict:
    stock = max(0, min(s.online_quantity, s.quantity - s.reserved_quantity)) if s.tracked else 0
    return {"id": s.id, "name": s.name, "game_id": s.game_id, "subtype": s.subtype, "price_cents": s.shelf_price_cents,
            "price": float(from_cents(s.shelf_price_cents)), "image_url": s.image_url or image, "description": s.notes,
            "made_to_order": s.made_to_order, "lead_time_days": s.lead_time_days, "available": stock}


@public_router.get("/items")
async def taller_items(game: str | None = None, subtype: str | None = Query(None, pattern="^(inserto|organizador|pieza)$"),
                       db: AsyncSession = Depends(get_db)):
    """Published Taller items: in stock online, or made to order (shown as "sobre pedido")."""
    enabled = await enabled_game_ids(db)
    q = select(Sku).where(Sku.category_id == "printed_3d", Sku.active.is_(True), Sku.available_online.is_(True),
                          Sku.shelf_price_cents.is_not(None), (Sku.game_id.is_(None)) | Sku.game_id.in_(enabled))
    if game:
        q = q.where(Sku.game_id == game)
    if subtype:
        q = q.where(Sku.subtype == subtype)
    rows = [s for s in (await db.execute(q.order_by(Sku.name))).scalars()
            if s.made_to_order or _item(s)["available"] > 0]
    return {"items": [_item(s) for s in rows]}


def _request_dict(r: TallerRequest, sku: Sku | None = None, customer: Customer | None = None) -> dict:
    out = {"id": r.id, "status": r.status, "game": r.game, "description": r.description, "quantity": r.quantity,
           "notes": r.notes, "photos": json.loads(r.photos or "[]"), "quote_cents": r.quote_cents,
           "lead_time_days": r.lead_time_days, "staff_reply": r.staff_reply, "order_id": r.order_id,
           "sku": {"id": sku.id, "name": sku.name} if sku else None,
           "created_at": r.created_at.isoformat() if r.created_at else None,
           "updated_at": r.updated_at.isoformat() if r.updated_at else None}
    if customer is not None:
        out["customer"] = {"id": customer.id, "name": customer.name, "email": customer.email, "phone": customer.phone}
    return out


def _url(path: str) -> str:
    return f"{settings.public_base_url.rstrip('/')}{path}"


@public_router.post("/requests", status_code=201)
async def create_request(description: str = Form(..., min_length=5, max_length=2000), game: str | None = Form(None, max_length=120),
                         notes: str | None = Form(None, max_length=1000), quantity: int = Form(1, ge=1, le=50),
                         sku_id: int | None = Form(None), photos: list[UploadFile] = File(default=[]),
                         db: AsyncSession = Depends(get_db), customer: Customer = Depends(require_customer)):
    if len(photos) > MAX_PHOTOS:
        raise HTTPException(422, f"máximo {MAX_PHOTOS} fotos")
    sku = await db.get(Sku, sku_id) if sku_id else None
    if sku_id and (sku is None or sku.category_id != "printed_3d" or not sku.active):
        raise HTTPException(404, "pieza no encontrada")
    waiting = (await db.execute(select(func.count()).select_from(TallerRequest).where(
        TallerRequest.customer_id == customer.id, TallerRequest.status == "new"))).scalar()
    if waiting >= 5:
        raise HTTPException(429, "ya tienes 5 solicitudes esperando respuesta; espera a que te contestemos")
    blobs = []
    for f in photos:
        data = await f.read(MAX_BYTES + 1)
        if len(data) > MAX_BYTES:
            raise HTTPException(413, "cada foto puede pesar hasta 6 MB")
        ext = _kind(data[:16])
        if ext is None:
            raise HTTPException(415, "las fotos deben ser JPG, PNG o WebP")
        blobs.append((data, ext))
    r = TallerRequest(customer_id=customer.id, sku_id=sku.id if sku else None, game=(game or "").strip() or None,
                      description=description.strip(), notes=(notes or "").strip() or None, quantity=quantity, status="new")
    db.add(r)
    await db.flush()
    names = []
    if blobs:
        d = _photo_dir(r.id)
        d.mkdir(parents=True, exist_ok=True)
        for data, ext in blobs:
            name = f"{secrets.token_hex(16)}.{ext}"
            (d / name).write_bytes(data)
            names.append(name)
    r.photos = json.dumps(names)
    await email.send(db, customer.email, "taller_received", customer.locale, name=customer.name.split(" ")[0],
                     url=_url("/taller#mis-solicitudes"), request_id=r.id)
    await db.commit()
    await db.refresh(r)
    return _request_dict(r, sku)


@public_router.get("/requests/mine")
async def my_requests(db: AsyncSession = Depends(get_db), customer: Customer = Depends(require_customer)):
    rows = (await db.execute(select(TallerRequest).where(TallerRequest.customer_id == customer.id)
                             .order_by(TallerRequest.id.desc()).limit(30))).scalars().all()
    return [_request_dict(r, await db.get(Sku, r.sku_id) if r.sku_id else None) for r in rows]


def _photo(r: TallerRequest | None, name: str) -> FileResponse:
    if r is None or not _NAME.match(name) or name not in json.loads(r.photos or "[]"):
        raise HTTPException(404, "foto no encontrada")
    path = _photo_dir(r.id) / name
    if not path.is_file():
        raise HTTPException(404, "foto no encontrada")
    media = {"jpg": "image/jpeg", "png": "image/png", "webp": "image/webp"}[name.rsplit(".", 1)[1]]
    return FileResponse(path, media_type=media, headers={"Cache-Control": "private, max-age=3600", "X-Content-Type-Options": "nosniff"})


@public_router.get("/requests/{rid}/photos/{name}")
async def my_photo(rid: int, name: str, db: AsyncSession = Depends(get_db), customer: Customer = Depends(require_customer)):
    r = await db.get(TallerRequest, rid)
    return _photo(r if r and r.customer_id == customer.id else None, name)


async def _create_order(db: AsyncSession, r: TallerRequest, customer: Customer) -> Order:
    """One untracked SKU per request (kept off the online catalog) and an order with one line."""
    from app.services import skus as sku_svc
    base = await db.get(Sku, r.sku_id) if r.sku_id else None
    name = f"Taller #{r.id}: {(base.name if base else r.description)[:80]}"
    sku = await sku_svc.create_sku(db, {"source": "scratch", "category_id": "printed_3d", "name": name, "tracked": False,
                                        "shelf_price_cents": r.quote_cents, "game_id": base.game_id if base else None,
                                        "notes": f"Solicitud del Taller #{r.id}"})
    sku.available_online = False
    total = r.quote_cents * r.quantity
    pickup = (today() + timedelta(days=max(1, r.lead_time_days or 1))).isoformat()
    order = Order(customer_id=customer.id, status="confirmed", subtotal_cents=total, total_cents=total, pickup_date=pickup,
                  notes=f"Taller #{r.id}. {r.description[:200]}")
    db.add(order)
    await db.flush()
    db.add(OrderLine(order_id=order.id, sku_id=sku.id, description=name, quantity=r.quantity, unit_price_cents=r.quote_cents))
    return order


class Decision(BaseModel):
    accept: bool


@public_router.post("/requests/{rid}/decision")
async def decide(rid: int, body: Decision, db: AsyncSession = Depends(get_db), customer: Customer = Depends(require_customer)):
    r = await db.get(TallerRequest, rid)
    if r is None or r.customer_id != customer.id:
        raise HTTPException(404, "solicitud no encontrada")
    if body.accept:
        if r.status != "quoted" or not r.quote_cents:
            raise HTTPException(409, "esta solicitud aún no tiene cotización")
        order = await _create_order(db, r, customer)
        r.status, r.order_id = "accepted", order.id
    else:
        if r.status not in OPEN:
            raise HTTPException(409, "esta solicitud ya está cerrada")
        r.status = "declined" if r.status == "quoted" else "cancelled"
    await db.commit()
    await db.refresh(r)
    return _request_dict(r)


# ---- staff ------------------------------------------------------------------------------------

@router.get("/requests")
async def staff_requests(status: str | None = Query(None, pattern="^(open|new|quoted|accepted|declined|rejected|cancelled|all)$"),
                         db: AsyncSession = Depends(get_db)):
    q = select(TallerRequest).order_by(TallerRequest.id.desc()).limit(200)
    if status in (None, "open"):
        q = q.where(TallerRequest.status.in_(OPEN))
    elif status != "all":
        q = q.where(TallerRequest.status == status)
    out = []
    for r in (await db.execute(q)).scalars():
        out.append(_request_dict(r, await db.get(Sku, r.sku_id) if r.sku_id else None, await db.get(Customer, r.customer_id)))
    return out


@router.get("/requests/{rid}/photos/{name}")
async def staff_photo(rid: int, name: str, db: AsyncSession = Depends(get_db)):
    return _photo(await db.get(TallerRequest, rid), name)


class Reply(BaseModel):
    action: str = Field(..., pattern="^(quote|reject)$")
    quote_cents: int | None = Field(None, ge=100, le=10_000_000)
    lead_time_days: int | None = Field(None, ge=1, le=120)
    staff_reply: str | None = Field(None, max_length=1000)


@router.patch("/requests/{rid}")
async def staff_reply(rid: int, body: Reply, db: AsyncSession = Depends(get_db), who: Actor = Depends(actor)):
    r = await db.get(TallerRequest, rid)
    if r is None:
        raise HTTPException(404, "solicitud no encontrada")
    if r.status not in OPEN:
        raise HTTPException(409, "esta solicitud ya está cerrada")
    c = await db.get(Customer, r.customer_id)
    first = c.name.split(" ")[0] if c else ""
    if body.action == "quote":
        if not body.quote_cents or not body.lead_time_days:
            raise HTTPException(422, "falta el precio o el tiempo de entrega")
        r.status, r.quote_cents, r.lead_time_days, r.staff_reply = "quoted", body.quote_cents, body.lead_time_days, body.staff_reply
        if c and c.is_active:
            await email.send(db, c.email, "taller_quote", c.locale, name=first, url=_url("/taller#mis-solicitudes"), request_id=r.id,
                             price=f"${body.quote_cents / 100:,.2f}", days=body.lead_time_days, reply=body.staff_reply or "")
    else:
        r.status, r.staff_reply = "rejected", body.staff_reply
        if c and c.is_active:
            await email.send(db, c.email, "taller_rejected", c.locale, name=first, url=_url("/taller"), request_id=r.id,
                             reply=body.staff_reply or "")
    await log_action(db, "taller_request", r.id, body.action, body.model_dump(exclude_none=True), actor=who)
    await db.commit()
    await db.refresh(r)
    return _request_dict(r, None, c)
