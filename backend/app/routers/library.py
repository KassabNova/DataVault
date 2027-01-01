"""Ludoteca API (E10). Public: info, games with filters and live availability, game detail.
Staff: games and copies (with CSV import), visits, loans, stats, BoardGameGeek fill."""
from __future__ import annotations

import csv
import io
import json
from datetime import datetime

from fastapi import APIRouter, Depends, File, HTTPException, Query, UploadFile
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.database import get_db
from app.models.library import LibraryCopy, LibraryGame, LibraryLoan, LibraryVisit
from app.models.sku import Sku
from app.security.deps import Actor, actor
from app.services import library as lib
from app.services.audit import log_action
from app.settings_registry import get_setting, set_setting
from app.store_time import today

public_router = APIRouter(prefix="/api/v1/public/library", tags=["ludoteca"])
router = APIRouter(prefix="/api/v1/library", tags=["ludoteca"])


def _game_dict(g: LibraryGame, a: dict | None = None) -> dict:
    out = {"id": g.id, "title": g.title, "slug": g.slug, "cover_url": g.cover_url, "summary": g.summary, "description_md": g.description_md,
           "players_min": g.players_min, "players_max": g.players_max, "players_best": json.loads(g.players_best or "[]"),
           "minutes_min": g.minutes_min, "minutes_max": g.minutes_max, "age_min": g.age_min, "complexity": g.complexity,
           "text_dependence": g.text_dependence, "tags": json.loads(g.tags or "[]"), "bgg_id": g.bgg_id, "sale_sku_id": g.sale_sku_id,
           "active": g.active}
    if a is not None:
        out.update(availability={k: v for k, v in a.items() if k != "languages"}, languages=sorted(a["languages"]), state=lib.state(a))
    return out


def _copy_dict(c: LibraryCopy, title: str | None = None) -> dict:
    return {"id": c.id, "game_id": c.game_id, "title": title, "code": c.code, "language": c.language, "edition": c.edition,
            "condition_notes": c.condition_notes, "shelf": c.shelf, "status": c.status}


async def access_skus(db: AsyncSession) -> tuple[Sku, Sku | None]:
    """The access SKU (created as 'Acceso ludoteca' $70 on first use) and the included drink, if configured."""
    from app.services import skus as sku_svc
    sid = int(await get_setting(db, "ludoteca_access_sku_id") or 0)
    sku = await db.get(Sku, sid) if sid else None
    if sku is None:
        sku = await sku_svc.create_sku(db, {"source": "scratch", "category_id": "service", "name": "Acceso ludoteca (por persona)",
                                            "shelf_price_cents": 7000, "quick_button": True})
        await set_setting(db, "ludoteca_access_sku_id", sku.id, actor="sistema")
    did = int(await get_setting(db, "ludoteca_included_drink_sku_id") or 0)
    return sku, (await db.get(Sku, did) if did else None)


# ---- public ----------------------------------------------------------------------------------

@public_router.get("/info")
async def info(db: AsyncSession = Depends(get_db)):
    sid = int(await get_setting(db, "ludoteca_access_sku_id") or 0)
    sku = await db.get(Sku, sid) if sid else None
    did = int(await get_setting(db, "ludoteca_included_drink_sku_id") or 0)
    drink = await db.get(Sku, did) if did else None
    rules = [r.strip() for r in (await get_setting(db, "ludoteca_rules_text") or "").splitlines() if r.strip()]
    return {"fee_cents": sku.shelf_price_cents if sku else 7000, "drink": drink.name if drink else "Calpis",
            "hours": await get_setting(db, "store_hours"), "rules": rules,
            "filters": {"players": lib.PLAYERS, "minutes": lib.MINUTES, "lang": lib.LANGS, "text": lib.TEXT,
                        "complexity": lib.COMPLEXITY, "age": lib.AGES}}


@public_router.get("/games")
async def public_games(q: str | None = None, players: str | None = None, minutes: str | None = None, lang: str | None = None,
                       text: str | None = Query(None, pattern="^(none|some|heavy)$"), complexity: str | None = Query(None, pattern="^[123]$"),
                       age: str | None = Query(None, pattern=r"^\d{1,2}$"), free: bool = False, db: AsyncSession = Depends(get_db)):
    games = (await db.execute(select(LibraryGame).where(LibraryGame.active.is_(True)).order_by(LibraryGame.title))).scalars().all()
    av = await lib.availability(db, [g.id for g in games])
    f = {"q": q, "players": players, "minutes": minutes, "lang": lang, "text": text, "complexity": complexity, "age": age, "free": free}
    rows = [_game_dict(g, av[g.id]) for g in games if av[g.id]["lendable"] and lib.matches(g, av[g.id], f)]
    return {"items": rows, "total": len(rows)}


@public_router.get("/games/{slug}")
async def public_game(slug: str, db: AsyncSession = Depends(get_db)):
    g = (await db.execute(select(LibraryGame).where(LibraryGame.slug == slug, LibraryGame.active.is_(True)))).scalar_one_or_none()
    a = (await lib.availability(db, [g.id]))[g.id] if g else None
    if g is None or not a["lendable"]:
        raise HTTPException(404, "juego no encontrado")
    copies = (await db.execute(select(LibraryCopy).where(LibraryCopy.game_id == g.id, LibraryCopy.status != "retired"))).scalars().all()
    out = _game_dict(g, a)
    out["copies"] = [{"language": c.language, "edition": c.edition, "free": c.status == "available"} for c in copies]
    sale = await db.get(Sku, g.sale_sku_id) if g.sale_sku_id else None
    out["sale"] = ({"id": sale.id, "price_cents": sale.shelf_price_cents}
                   if sale and sale.active and sale.available_online and sale.shelf_price_cents else None)
    return out


# ---- staff: games and copies -------------------------------------------------------------------

class GameIn(BaseModel):
    title: str = Field(..., min_length=1, max_length=160)
    cover_url: str | None = None
    summary: str | None = Field(None, max_length=400)
    description_md: str | None = None
    players_min: int | None = Field(None, ge=1, le=100)
    players_max: int | None = Field(None, ge=1, le=100)
    players_best: list[int] = []
    minutes_min: int | None = Field(None, ge=1, le=1440)
    minutes_max: int | None = Field(None, ge=1, le=1440)
    age_min: int | None = Field(None, ge=0, le=99)
    complexity: float | None = Field(None, ge=1, le=5)
    text_dependence: str | None = Field(None, pattern="^(none|some|heavy)$")
    tags: list[str] = []
    bgg_id: int | None = None
    sale_sku_id: int | None = None
    active: bool = True


@router.get("/games")
async def staff_games(db: AsyncSession = Depends(get_db)):
    games = (await db.execute(select(LibraryGame).order_by(LibraryGame.title))).scalars().all()
    av = await lib.availability(db, [g.id for g in games])
    return [_game_dict(g, av[g.id]) for g in games]


async def _save_game(db, g: LibraryGame, body: GameIn) -> LibraryGame:
    if body.players_min and body.players_max and body.players_max < body.players_min:
        raise HTTPException(422, "el máximo de jugadores es menor que el mínimo")
    if body.sale_sku_id and await db.get(Sku, body.sale_sku_id) is None:
        raise HTTPException(404, "el producto a la venta no existe")
    data = body.model_dump()
    data["players_best"], data["tags"] = json.dumps(sorted(set(data["players_best"]))), json.dumps(data["tags"], ensure_ascii=False)
    for k, v in data.items():
        setattr(g, k, v)
    g.slug = await lib.unique_slug(db, g.title, g.id)
    db.add(g)
    await db.flush()
    return g


@router.post("/games", status_code=201)
async def create_game(body: GameIn, db: AsyncSession = Depends(get_db), who: Actor = Depends(actor)):
    g = await _save_game(db, LibraryGame(), body)
    await log_action(db, "library_game", g.id, "create", {"title": g.title}, actor=who)
    await db.commit()
    return _game_dict(g)


@router.put("/games/{gid}")
async def edit_game(gid: int, body: GameIn, db: AsyncSession = Depends(get_db), who: Actor = Depends(actor)):
    g = await db.get(LibraryGame, gid)
    if g is None:
        raise HTTPException(404, "juego no encontrado")
    await _save_game(db, g, body)
    await log_action(db, "library_game", g.id, "update", {"title": g.title}, actor=who)
    await db.commit()
    return _game_dict(g)


class CopyIn(BaseModel):
    game_id: int
    code: str | None = Field(None, max_length=20)
    language: str = Field("es", pattern="^(es|en|multi|other)$")
    edition: str | None = None
    condition_notes: str | None = None
    shelf: str | None = None


@router.get("/copies")
async def list_copies(game_id: int | None = None, db: AsyncSession = Depends(get_db)):
    q = select(LibraryCopy, LibraryGame.title).join(LibraryGame, LibraryGame.id == LibraryCopy.game_id).order_by(LibraryCopy.code)
    if game_id:
        q = q.where(LibraryCopy.game_id == game_id)
    return [_copy_dict(c, t) for c, t in (await db.execute(q)).all()]


@router.post("/copies", status_code=201)
async def create_copy(body: CopyIn, db: AsyncSession = Depends(get_db), who: Actor = Depends(actor)):
    if await db.get(LibraryGame, body.game_id) is None:
        raise HTTPException(404, "juego no encontrado")
    code = (body.code or "").strip().upper() or await lib.next_code(db)
    if (await db.execute(select(LibraryCopy.id).where(LibraryCopy.code == code))).first():
        raise HTTPException(409, f"ya hay una copia {code}")
    c = LibraryCopy(**{**body.model_dump(), "code": code}, status="available", acquired_at=today())
    db.add(c)
    await db.flush()
    await log_action(db, "library_copy", c.id, "create", {"code": code}, actor=who)
    await db.commit()
    return _copy_dict(c)


class CopyEdit(BaseModel):
    language: str | None = Field(None, pattern="^(es|en|multi|other)$")
    edition: str | None = None
    condition_notes: str | None = None
    shelf: str | None = None
    status: str | None = Field(None, pattern="^(available|missing_pieces|in_repair|retired)$")


@router.patch("/copies/{cid}")
async def edit_copy(cid: int, body: CopyEdit, db: AsyncSession = Depends(get_db), who: Actor = Depends(actor)):
    c = await db.get(LibraryCopy, cid)
    if c is None:
        raise HTTPException(404, "copia no encontrada")
    data = body.model_dump(exclude_unset=True)
    if "status" in data and c.status == "on_loan":
        raise HTTPException(409, "la copia está en una mesa; regrésala primero")
    for k, v in data.items():
        setattr(c, k, v)
    if data.get("status") == "retired":
        c.retired_at = datetime.utcnow()
    await log_action(db, "library_copy", c.id, "update", data, actor=who)
    await db.commit()
    return _copy_dict(c)


@router.get("/copies/{cid}/history")
async def copy_history(cid: int, db: AsyncSession = Depends(get_db)):
    from app.models.audit import AuditLog
    loans = (await db.execute(select(LibraryLoan, LibraryVisit).join(LibraryVisit, LibraryVisit.id == LibraryLoan.visit_id)
                              .where(LibraryLoan.copy_id == cid).order_by(LibraryLoan.out_at.desc()).limit(100))).all()
    notes = (await db.execute(select(AuditLog).where(AuditLog.entity_type == "library_copy", AuditLog.entity_id == cid)
                              .order_by(AuditLog.id.desc()).limit(50))).scalars().all()
    return {"loans": [{"out_at": l.out_at.isoformat(), "back_at": l.back_at.isoformat() if l.back_at else None,
                       "complete": l.returned_complete, "note": l.return_note, "table": v.table_label} for l, v in loans],
            "changes": [{"at": n.created_at.isoformat() if n.created_at else None, "action": n.action, "changes": n.changes} for n in notes]}


@router.post("/import")
async def import_csv(file: UploadFile = File(...), db: AsyncSession = Depends(get_db), who: Actor = Depends(actor)):
    """CSV with columns titulo, idioma (es/en/multi), copias [, jugadores_min, jugadores_max, minutos, edad, estante]."""
    raw = (await file.read(2_000_001)).decode("utf-8-sig", errors="replace")
    if len(raw) > 2_000_000:
        raise HTTPException(413, "el archivo es muy grande")
    rows = list(csv.DictReader(io.StringIO(raw)))
    if not rows or "titulo" not in {k.strip().lower() for k in rows[0]}:
        raise HTTPException(422, "el CSV necesita al menos la columna «titulo»")
    games = copies = 0
    errors = []
    by_title = {g.title.lower(): g for g in (await db.execute(select(LibraryGame))).scalars()}
    for i, r in enumerate(rows, 2):
        r = {k.strip().lower(): (v or "").strip() for k, v in r.items() if k}
        title = r.get("titulo")
        if not title:
            errors.append(f"fila {i}: sin título")
            continue
        g = by_title.get(title.lower())
        def num(k):
            return int(r[k]) if r.get(k, "").isdigit() else None
        if g is None:
            mins = num("minutos")
            g = LibraryGame(title=title, slug=await lib.unique_slug(db, title), players_min=num("jugadores_min"),
                            players_max=num("jugadores_max"), minutes_min=mins, minutes_max=mins, age_min=num("edad"))
            db.add(g)
            await db.flush()
            by_title[title.lower()] = g
            games += 1
        lang = r.get("idioma", "es").lower() or "es"
        if lang not in lib.LANGS:
            errors.append(f"fila {i}: idioma «{lang}» no válido (es, en, multi, other)")
            continue
        for _ in range(max(1, min(num("copias") or 1, 20))):
            db.add(LibraryCopy(game_id=g.id, code=await lib.next_code(db), language=lang, shelf=r.get("estante") or None,
                               status="available", acquired_at=today()))
            await db.flush()
            copies += 1
    await log_action(db, "library", 0, "import", {"games": games, "copies": copies, "errors": len(errors)}, actor=who)
    await db.commit()
    return {"games": games, "copies": copies, "errors": errors[:50]}


# ---- staff: visits and loans ------------------------------------------------------------------

class VisitIn(BaseModel):
    people: int = Field(1, ge=1, le=50)
    table_label: str | None = Field(None, max_length=40)
    customer_id: int | None = None
    notes: str | None = None


async def _visit_dict(db, v: LibraryVisit, closing: int | None = None) -> dict:
    loans = (await db.execute(select(LibraryLoan, LibraryCopy, LibraryGame).join(LibraryCopy, LibraryCopy.id == LibraryLoan.copy_id)
                              .join(LibraryGame, LibraryGame.id == LibraryCopy.game_id).where(LibraryLoan.visit_id == v.id)
                              .order_by(LibraryLoan.out_at))).all()
    return {"id": v.id, "date": v.date.isoformat(), "table_label": v.table_label, "people": v.people, "customer_id": v.customer_id,
            "sale_id": v.sale_id, "paid": v.sale_id is not None, "opened_at": v.opened_at.isoformat() if v.opened_at else None,
            "closed_at": v.closed_at.isoformat() if v.closed_at else None, "notes": v.notes,
            "loans": [{"id": l.id, "copy_id": c.id, "code": c.code, "title": g.title, "out_at": l.out_at.isoformat(),
                       "back_at": l.back_at.isoformat() if l.back_at else None, "complete": l.returned_complete,
                       "overdue": l.back_at is None and lib.overdue(l, closing)} for l, c, g in loans]}


async def _closing(db) -> int | None:
    from app.services.events import parse_open_hours
    hours = parse_open_hours(await get_setting(db, "events_open_hours"))
    day = hours[today().weekday()] if hours else None
    return day[1] if day else None


@router.get("/pos-info")
async def pos_info(db: AsyncSession = Depends(get_db)):
    """What the POS adds when it opens a visit: the access SKU and the included drink."""
    from app.services import skus as sku_svc
    access, drink = await access_skus(db)
    await db.commit()
    rows = await sku_svc.describe(db, [s for s in (access, drink) if s])
    return {"access": rows[0], "drink": rows[1] if drink else None}


@router.get("/visits")
async def list_visits(day: str | None = None, db: AsyncSession = Depends(get_db)):
    from datetime import date as d
    when = d.fromisoformat(day) if day else today()
    closing = await _closing(db)
    rows = (await db.execute(select(LibraryVisit).where(LibraryVisit.date == when).order_by(LibraryVisit.id.desc()))).scalars().all()
    return [await _visit_dict(db, v, closing) for v in rows]


@router.post("/visits", status_code=201)
async def open_visit(body: VisitIn, db: AsyncSession = Depends(get_db), who: Actor = Depends(actor)):
    v = LibraryVisit(date=today(), opened_at=datetime.utcnow(), **body.model_dump())
    db.add(v)
    await db.flush()
    await log_action(db, "library_visit", v.id, "open", body.model_dump(), actor=who)
    await db.commit()
    return await _visit_dict(db, v)


class VisitEdit(BaseModel):
    people: int | None = Field(None, ge=1, le=50)
    table_label: str | None = None
    sale_id: int | None = None
    notes: str | None = None
    close: bool | None = None


@router.patch("/visits/{vid}")
async def edit_visit(vid: int, body: VisitEdit, db: AsyncSession = Depends(get_db), who: Actor = Depends(actor)):
    from app.models.sale import Sale
    v = await db.get(LibraryVisit, vid)
    if v is None:
        raise HTTPException(404, "visita no encontrada")
    data = body.model_dump(exclude_unset=True)
    if data.get("sale_id") and await db.get(Sale, data["sale_id"]) is None:
        raise HTTPException(404, "venta no encontrada")
    if data.pop("close", None):
        if await lib.open_loans(db, v.id):
            raise HTTPException(409, "la mesa todavía tiene un juego; regrésalo antes de cerrar")
        v.closed_at = datetime.utcnow()
    for k, val in data.items():
        setattr(v, k, val)
    await log_action(db, "library_visit", v.id, "update", body.model_dump(exclude_unset=True), actor=who)
    await db.commit()
    return await _visit_dict(db, v)


class LendIn(BaseModel):
    visit_id: int
    code: str = Field(..., min_length=1)
    override: bool = False


@router.post("/loans", status_code=201)
async def lend(body: LendIn, db: AsyncSession = Depends(get_db), who: Actor = Depends(actor)):
    v = await db.get(LibraryVisit, body.visit_id)
    c = (await db.execute(select(LibraryCopy).where(LibraryCopy.code == body.code.strip().upper()))).scalar_one_or_none()
    if v is None or c is None:
        raise HTTPException(404, "no encontramos esa mesa o esa copia")
    try:
        loan = await lib.lend(db, v, c, override=body.override, staff_id=who.staff.id if who.staff else None)
    except lib.LibraryError as exc:
        raise HTTPException(409, str(exc))
    await log_action(db, "library_loan", loan.id, "lend", {"code": c.code, "visit": v.id, "override": body.override}, actor=who)
    await db.commit()
    return {"id": loan.id, "code": c.code}


class ReturnIn(BaseModel):
    complete: bool = True
    note: str | None = Field(None, max_length=400)


@router.post("/loans/{lid}/return")
async def give_back(lid: int, body: ReturnIn, db: AsyncSession = Depends(get_db), who: Actor = Depends(actor)):
    loan = await db.get(LibraryLoan, lid)
    if loan is None:
        raise HTTPException(404, "préstamo no encontrado")
    if not body.complete and not (body.note or "").strip():
        raise HTTPException(422, "anota qué falta")
    try:
        await lib.give_back(db, loan, body.complete, body.note)
    except lib.LibraryError as exc:
        raise HTTPException(409, str(exc))
    await log_action(db, "library_loan", loan.id, "return", body.model_dump(), actor=who)
    await db.commit()
    return {"id": loan.id, "complete": loan.returned_complete}


@router.get("/loans/open")
async def loans_open(db: AsyncSession = Depends(get_db)):
    closing = await _closing(db)
    rows = (await db.execute(select(LibraryLoan, LibraryCopy, LibraryGame, LibraryVisit)
                             .join(LibraryCopy, LibraryCopy.id == LibraryLoan.copy_id).join(LibraryGame, LibraryGame.id == LibraryCopy.game_id)
                             .join(LibraryVisit, LibraryVisit.id == LibraryLoan.visit_id).where(LibraryLoan.back_at.is_(None))
                             .order_by(LibraryLoan.out_at))).all()
    return [{"id": l.id, "code": c.code, "title": g.title, "table": v.table_label, "visit_id": v.id, "out_at": l.out_at.isoformat(),
             "overdue": lib.overdue(l, closing)} for l, c, g, v in rows]


@router.get("/stats")
async def library_stats(days: int = Query(30, ge=1, le=365), db: AsyncSession = Depends(get_db)):
    return await lib.stats(db, days)


# ---- BoardGameGeek ---------------------------------------------------------------------------

@router.get("/bgg/search")
async def bgg_search(q: str = Query(..., min_length=2), db: AsyncSession = Depends(get_db)):
    from app.library import bgg
    token = await get_setting(db, "bgg_api_token")
    if not token:
        raise HTTPException(409, "falta el token de BoardGameGeek en Configuración → Ludoteca")
    try:
        return await bgg.search(token, q)
    except (bgg.BggError, Exception) as exc:   # noqa: BLE001 — network or parse errors become a message
        raise HTTPException(502, f"BoardGameGeek no respondió: {exc}")


@router.get("/bgg/thing/{bgg_id}")
async def bgg_thing(bgg_id: int, db: AsyncSession = Depends(get_db)):
    from app.library import bgg
    token = await get_setting(db, "bgg_api_token")
    if not token:
        raise HTTPException(409, "falta el token de BoardGameGeek en Configuración → Ludoteca")
    try:
        return await bgg.thing(token, bgg_id)
    except (bgg.BggError, Exception) as exc:   # noqa: BLE001
        raise HTTPException(502, f"BoardGameGeek no respondió: {exc}")


# --- E12 R2: table reservations -------------------------------------------------------------------------------

from app.models.customer import Customer as _Customer  # noqa: E402
from app.security.deps import get_current_customer as _get_customer  # noqa: E402
from app.services import tables as _tables  # noqa: E402
from app.services.auth import require_customer as _require_customer  # noqa: E402


class TableIn(BaseModel):
    day: str = Field(min_length=10, max_length=10)
    start_time: str = Field(min_length=5, max_length=5)
    hours: float = 2
    people: int = 2
    note: str | None = Field(None, max_length=200)


@public_router.get("/tables")
async def public_tables(db: AsyncSession = Depends(get_db), customer: _Customer | None = Depends(_get_customer)):
    """Reserved tables per day (counts only) and, logged in, your reservations."""
    await _tables.expire(db)
    await db.commit()
    mine = []
    if customer:
        from app.models.library import TableReservation
        mine = [_tables.to_dict(r) for r in (await db.execute(select(TableReservation).where(
            TableReservation.customer_id == customer.id, TableReservation.day >= today()).order_by(
            TableReservation.day, TableReservation.start_time))).scalars()]
    return {"days": await _tables.day_counts(db), "mine": mine, "hold_minutes": int(await get_setting(db, "table_hold_minutes"))}


@public_router.post("/tables", status_code=201)
async def book_table(body: TableIn, db: AsyncSession = Depends(get_db), customer: _Customer = Depends(_require_customer)):
    try:
        r = await _tables.book(db, customer.id, body.day, body.start_time, body.hours, body.people, body.note)
    except _tables.TableError as e:
        raise HTTPException(400, str(e))
    await db.commit()
    return _tables.to_dict(r)


@public_router.delete("/tables/{rid}", status_code=204)
async def cancel_table(rid: int, db: AsyncSession = Depends(get_db), customer: _Customer = Depends(_require_customer)):
    from app.models.library import TableReservation
    r = await db.get(TableReservation, rid)
    if r is None or r.customer_id != customer.id:
        raise HTTPException(404, "reserva no encontrada")
    if r.status == "booked":
        r.status = "cancelled"
    await db.commit()


@router.get("/tables")
async def staff_tables(day: str | None = None, db: AsyncSession = Depends(get_db)):
    from datetime import date as d
    from app.models.library import TableReservation
    await _tables.expire(db)
    await db.commit()
    when = d.fromisoformat(day) if day else today()
    rows = (await db.execute(select(TableReservation, _Customer.name).join(_Customer, _Customer.id == TableReservation.customer_id)
                             .where(TableReservation.day == when).order_by(TableReservation.start_time))).all()
    return [_tables.to_dict(r, n) for r, n in rows]


class ArriveIn(BaseModel):
    table_label: str | None = Field(None, max_length=40)


@router.post("/tables/{rid}/arrive")
async def table_arrive(rid: int, body: ArriveIn | None = None, db: AsyncSession = Depends(get_db), who: Actor = Depends(actor)):
    try:
        r = await _tables.arrive(db, rid, body.table_label if body else None)
    except _tables.TableError as e:
        raise HTTPException(404, str(e))
    await log_action(db, "table_reservation", r.id, "arrive", {"visit_id": r.visit_id}, actor=who)
    await db.commit()
    return _tables.to_dict(r)


@router.post("/tables/{rid}/no-show")
async def table_no_show(rid: int, db: AsyncSession = Depends(get_db)):
    from app.models.library import TableReservation
    r = await db.get(TableReservation, rid)
    if r is None:
        raise HTTPException(404, "reserva no encontrada")
    r.status = "no_show"
    await db.commit()
    return _tables.to_dict(r)


@router.get("/tables/stats")
async def table_stats(days: int = Query(30, ge=1, le=365), db: AsyncSession = Depends(get_db)):
    return await _tables.stats(db, days)
