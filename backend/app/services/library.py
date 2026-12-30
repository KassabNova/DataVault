"""Ludoteca (E10): lend, give back, availability, stats, public filters."""
from __future__ import annotations

import json
import re
import unicodedata
from datetime import datetime, timedelta, timezone

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.library import LibraryCopy, LibraryGame, LibraryLoan, LibraryVisit
from app.store_time import store_tz, today

COPY_STATUSES = ("available", "on_loan", "missing_pieces", "in_repair", "retired")
LANGS = {"es": "Español", "en": "Inglés", "multi": "Multi", "other": "Otro"}
TEXT = {"none": "Sin texto", "some": "Algo de texto", "heavy": "Mucho texto"}
PLAYERS = {"2": "2", "3-4": "3 a 4", "5-": "5 o más"}
MINUTES = {"0-30": "Menos de 30 min", "30-60": "30 a 60 min", "60-120": "1 a 2 horas", "120-": "Más de 2 horas"}
COMPLEXITY = {"1": "Ligero (1–2)", "2": "Medio (2–3)", "3": "Pesado (3–5)"}
AGES = {"6": "Desde 6", "8": "Desde 8", "10": "Desde 10", "12": "Desde 12", "14": "Desde 14"}


class LibraryError(ValueError):
    pass


def slugify(title: str) -> str:
    s = unicodedata.normalize("NFKD", title).encode("ascii", "ignore").decode().lower()
    return re.sub(r"[^a-z0-9]+", "-", s).strip("-") or "juego"


async def unique_slug(db: AsyncSession, title: str, game_id: int | None = None) -> str:
    base, n = slugify(title), 1
    slug = base
    while (row := (await db.execute(select(LibraryGame.id).where(LibraryGame.slug == slug))).scalar()) and row != game_id:
        n += 1
        slug = f"{base}-{n}"
    return slug


async def next_code(db: AsyncSession) -> str:
    codes = (await db.execute(select(LibraryCopy.code).where(LibraryCopy.code.like("L%")))).scalars().all()
    n = max((int(c[1:]) for c in codes if c[1:].isdigit()), default=0) + 1
    return f"L{n:03d}"


async def open_loans(db: AsyncSession, visit_id: int | None = None) -> list[LibraryLoan]:
    q = select(LibraryLoan).where(LibraryLoan.back_at.is_(None))
    if visit_id:
        q = q.where(LibraryLoan.visit_id == visit_id)
    return list((await db.execute(q.order_by(LibraryLoan.out_at))).scalars())


async def lend(db: AsyncSession, visit: LibraryVisit, copy: LibraryCopy, *, override: bool = False, staff_id: int | None = None) -> LibraryLoan:
    """'Un juego a la vez' per visit unless override; only available copies."""
    if visit.closed_at is not None:
        raise LibraryError("esa visita ya se cerró")
    if copy.status != "available":
        label = {"on_loan": "está en otra mesa", "missing_pieces": "tiene piezas faltantes", "in_repair": "está en reparación",
                 "retired": "está retirada"}.get(copy.status, copy.status)
        raise LibraryError(f"la copia {copy.code} no se puede prestar: {label}")
    if not override and await open_loans(db, visit.id):
        raise LibraryError("esta mesa ya tiene un juego; que lo regresen primero (o autoriza otro)")
    loan = LibraryLoan(visit_id=visit.id, copy_id=copy.id, out_at=datetime.utcnow(), staff_user_id=staff_id)
    copy.status = "on_loan"
    db.add(loan)
    await db.flush()
    return loan


async def give_back(db: AsyncSession, loan: LibraryLoan, complete: bool, note: str | None = None) -> LibraryLoan:
    if loan.back_at is not None:
        raise LibraryError("ese préstamo ya se regresó")
    copy = await db.get(LibraryCopy, loan.copy_id)
    loan.back_at, loan.returned_complete, loan.return_note = datetime.utcnow(), complete, (note or "").strip() or None
    copy.status = "available" if complete else "missing_pieces"
    if not complete and loan.return_note:
        copy.condition_notes = f"{copy.condition_notes + ' · ' if copy.condition_notes else ''}{loan.return_note}"
    await db.flush()
    return loan


def overdue(loan: LibraryLoan, closing_minutes: int | None) -> bool:
    """Still out from an earlier day, or past today's closing time."""
    out_local = loan.out_at.replace(tzinfo=timezone.utc).astimezone(store_tz())
    if out_local.date() < today():
        return True
    if closing_minutes is None:
        return False
    now = datetime.now(store_tz())
    return now.hour * 60 + now.minute >= min(closing_minutes, 24 * 60 - 1)


async def availability(db: AsyncSession, game_ids: list[int]) -> dict[int, dict]:
    out: dict[int, dict] = {g: {"available": 0, "on_loan": 0, "out_of_service": 0, "lendable": 0, "languages": set()} for g in game_ids}
    if not game_ids:
        return out
    for c in (await db.execute(select(LibraryCopy).where(LibraryCopy.game_id.in_(game_ids)))).scalars():
        a = out[c.game_id]
        if c.status == "retired":
            continue
        a["lendable"] += 1
        a["languages"].add(c.language)
        if c.status == "available":
            a["available"] += 1
        elif c.status == "on_loan":
            a["on_loan"] += 1
        else:
            a["out_of_service"] += 1
    return out


def state(a: dict) -> str:
    return "disponible" if a["available"] else "en_mesa" if a["on_loan"] else "fuera_de_servicio"


def _rng(key: str) -> tuple[int, int | None]:
    a, b = key.split("-") if "-" in key else (key, key)
    return int(a), (int(b) if b else None)


def matches(g: LibraryGame, a: dict, f: dict[str, str | None]) -> bool:
    if f.get("q"):
        hay = (g.title + " " + " ".join(json.loads(g.tags or "[]"))).lower()
        if not all(w in hay for w in f["q"].lower().split()):
            return False
    if f.get("players"):
        lo, hi = _rng(f["players"])
        pmin, pmax = g.players_min or 0, g.players_max or g.players_min or 0
        if not pmin or pmax < lo or (hi is not None and pmin > hi):
            return False
    if f.get("minutes"):
        lo, hi = _rng(f["minutes"])
        mmin, mmax = g.minutes_min or 0, g.minutes_max or g.minutes_min or 0
        if not mmin or mmax < lo or (hi is not None and mmin >= hi):
            return False
    if f.get("lang") and f["lang"] not in a["languages"] and "multi" not in a["languages"]:
        return False
    if f.get("text") and g.text_dependence != f["text"]:
        return False
    if f.get("complexity"):
        lo = {"1": (0, 2), "2": (2, 3), "3": (3, 6)}[f["complexity"]]
        if g.complexity is None or not lo[0] <= g.complexity < lo[1]:
            return False
    if f.get("age") and (g.age_min is None or g.age_min > int(f["age"])):
        return False
    if f.get("free") and not a["available"]:
        return False
    return True


async def stats(db: AsyncSession, days: int) -> dict:
    since = datetime.utcnow() - timedelta(days=days)
    plays = dict((await db.execute(select(LibraryCopy.game_id, func.count(LibraryLoan.id)).join(LibraryCopy, LibraryCopy.id == LibraryLoan.copy_id)
                                   .where(LibraryLoan.out_at >= since).group_by(LibraryCopy.game_id))).all())
    games = (await db.execute(select(LibraryGame).where(LibraryGame.active.is_(True)))).scalars().all()
    lendable = await availability(db, [g.id for g in games])
    ranked = sorted(((g, plays.get(g.id, 0)) for g in games if lendable[g.id]["lendable"]), key=lambda x: (-x[1], x[0].title))
    visits = (await db.execute(select(func.count(LibraryVisit.id), func.coalesce(func.sum(LibraryVisit.people), 0))
                               .where(LibraryVisit.date >= (today() - timedelta(days=days))))).one()
    return {"days": days, "visits": visits[0], "people": visits[1],
            "most_played": [{"id": g.id, "title": g.title, "plays": n} for g, n in ranked if n][:15],
            "never_played": [{"id": g.id, "title": g.title} for g, n in ranked if not n]}
