"""TCGCSV singles with no catalog card, for games whose catalog comes from elsewhere (MTG: Scryfall, D13).

Almost all of them are art cards, tokens and products without a collector number, which the store doesn't sell as
singles; `kind` sorts those out so the count staff see is only the `other` ones. A staff match gives the card the
TCGplayer product id (or the etched id), so TCGCSV's price applies from the next sync; the Scryfall sync keeps a
manual id when Scryfall has none for that card."""
from __future__ import annotations

import csv
import io
import re
from datetime import datetime
from pathlib import Path

from sqlalchemy import func, or_, select

from app.catalog.tcgcsv_apply import clean_name, is_single
from app.models.card import Card
from app.models.catalog import TcgcsvUnmatched
from app.models.game import CardSet

KINDS = ("other", "art", "token", "helper", "no_number")


class Conflict(ValueError):
    pass


def kind_of(name: str, number: str | None) -> str:
    n = (name or "").lower()
    if "art card" in n or "art series" in n:
        return "art"
    if "token" in n or "emblem" in n:
        return "token"
    if "theme card" in n or "minigame" in n or "helper card" in n:   # Jumpstart theme cards, AFR minigames, helpers
        return "helper"
    if not (number or "").strip():
        return "no_number"
    return "other"


def _norm_number(n: str | None) -> str:
    n = (n or "").strip().lower()
    return n.lstrip("0") or ("0" if n else "")


def base_name(name: str) -> str:
    """"Sol Ring (Borderless)" → "sol ring"; TCGplayer adds the printing in brackets."""
    return re.sub(r"\s*[\(\[].*?[\)\]]", "", name or "").strip().lower()


async def record_group(db, game_id: str, group_id: int, set_id: str | None, unmatched: dict[int, dict],
                       now: datetime | None = None) -> None:
    """Sync one TCGCSV file's unmatched singles into the table. Rows of that group that are now matched (or gone from
    the file) are dropped, except staff matches, which stay as the record of the decision."""
    now = now or datetime.utcnow()
    have = {r.tcgplayer_id: r for r in (await db.execute(select(TcgcsvUnmatched).where(
        TcgcsvUnmatched.game_id == game_id, TcgcsvUnmatched.group_id == group_id))).scalars()}
    for pid, r in unmatched.items():
        row = have.pop(pid, None) or await db.get(TcgcsvUnmatched, pid)
        number = (r.get("extNumber") or "").strip() or None
        if row is None:
            row = TcgcsvUnmatched(tcgplayer_id=pid, game_id=game_id, status="open")
            db.add(row)
        elif row.status == "matched":          # the card lost the id again: back to review
            row.status, row.card_id, row.decided_by, row.decided_at = "open", None, None, None
        row.group_id, row.set_id, row.name, row.number = group_id, set_id, r.get("name") or "?", number
        row.rarity = r.get("extRarity") or None
        row.image_url = r.get("imageUrl") if r.get("imageCount", "1") != "0" else None
        row.kind, row.last_seen = kind_of(row.name, number), now
    for row in have.values():
        if row.status != "matched":
            await db.delete(row)
    await db.flush()


async def rebuild(db, game_id: str, current_dir: Path) -> dict:
    """Fill the table from the TCGCSV files already on disk (first time, or «Revisar de nuevo»)."""
    known = set()
    for t, e in (await db.execute(select(Card.tcgplayer_id, Card.tcgplayer_etched_id).where(Card.game_id == game_id))).all():
        known.update(x for x in (t, e) if x)
    sets = {g: s for s, g in (await db.execute(select(CardSet.id, CardSet.tcgcsv_group_id).where(
        CardSet.game_id == game_id, CardSet.tcgcsv_group_id.is_not(None)))).all()}
    files = 0
    for f in sorted(current_dir.glob("*.csv")):
        if not f.stem.isdigit():
            continue
        gid, un = int(f.stem), {}
        for r in csv.DictReader(io.StringIO(f.read_text(encoding="utf-8"))):
            try:
                pid = int(r.get("productId") or 0)
            except ValueError:
                continue
            if pid and pid not in known and pid not in un and is_single(r):
                r["name"] = clean_name(r)
                un[pid] = r
        await record_group(db, game_id, gid, sets.get(gid), un)
        files += 1
    return {"files": files, **await counts(db, game_id)}


async def counts(db, game_id: str) -> dict:
    out = {"open": {k: 0 for k in KINDS}, "ignored": 0, "matched": 0}
    for kind, status, n in (await db.execute(select(TcgcsvUnmatched.kind, TcgcsvUnmatched.status, func.count())
                                             .where(TcgcsvUnmatched.game_id == game_id)
                                             .group_by(TcgcsvUnmatched.kind, TcgcsvUnmatched.status))).all():
        if status == "open":
            out["open"][kind] = out["open"].get(kind, 0) + n
        else:
            out[status] += n
    return out


def _card_dict(c: Card, set_name: str | None, set_code: str | None) -> dict:
    return {"id": c.id, "name": c.name_en, "set_id": c.set_id, "set_name": set_name, "set_code": set_code,
            "number": c.collector_number, "rarity": c.rarity, "image": c.local_thumb or c.image_url_small,
            "slug": c.slug, "tcgplayer_id": c.tcgplayer_id, "tcgplayer_etched_id": c.tcgplayer_etched_id}


async def candidates(db, row: TcgcsvUnmatched, limit: int = 6) -> list[dict]:
    """Best guesses: same set and number, then same set and name, then same name anywhere."""
    q = select(Card, CardSet.name, CardSet.code).join(CardSet, CardSet.id == Card.set_id).where(
        Card.game_id == row.game_id, Card.delisted_at.is_(None))
    name = base_name(row.name)
    out: dict[str, dict] = {}
    if row.set_id:
        for c, sn, sc in (await db.execute(q.where(Card.set_id == row.set_id, or_(
                func.lower(Card.name_en) == name, Card.collector_number == (row.number or "")))
                .limit(40))).all():
            if _norm_number(c.collector_number) == _norm_number(row.number) or c.name_en.lower() == name:
                out[c.id] = _card_dict(c, sn, sc)
    if len(out) < limit and name:
        for c, sn, sc in (await db.execute(q.where(func.lower(Card.name_en) == name).limit(limit * 2))).all():
            out.setdefault(c.id, _card_dict(c, sn, sc))
    same = lambda d: (d["set_id"] == row.set_id, _norm_number(d["number"]) == _norm_number(row.number))  # noqa: E731
    return sorted(out.values(), key=same, reverse=True)[:limit]


async def match(db, pid: int, card_id: str, etched: bool, actor: str) -> TcgcsvUnmatched:
    row = await db.get(TcgcsvUnmatched, pid)
    card = await db.get(Card, card_id)
    if row is None or card is None or card.game_id != row.game_id:
        raise LookupError("no encontrado")
    field = "tcgplayer_etched_id" if etched else "tcgplayer_id"
    if getattr(card, field) not in (None, pid):
        raise Conflict(f"esa carta ya tiene el id {getattr(card, field)}")
    other = (await db.execute(select(Card.id).where(Card.game_id == card.game_id, Card.id != card.id, or_(
        Card.tcgplayer_id == pid, Card.tcgplayer_etched_id == pid)))).scalar()
    if other:
        raise Conflict(f"el id ya es de {other}")
    setattr(card, field, pid)
    row.status, row.card_id, row.etched = "matched", card.id, etched
    row.decided_by, row.decided_at = actor, datetime.utcnow()
    await db.flush()
    return row


async def set_status(db, pid: int, status: str, actor: str) -> TcgcsvUnmatched:
    """ignored, or back to open (undoing a match removes the id from the card)."""
    row = await db.get(TcgcsvUnmatched, pid)
    if row is None:
        raise LookupError("no encontrado")
    if row.status == "matched" and row.card_id:
        card = await db.get(Card, row.card_id)
        if card is not None:
            if card.tcgplayer_id == pid:
                card.tcgplayer_id = None
            if card.tcgplayer_etched_id == pid:
                card.tcgplayer_etched_id = None
    row.status, row.card_id, row.etched = status, None, False
    row.decided_by, row.decided_at = actor, datetime.utcnow()
    await db.flush()
    return row


async def manual_ids(db, game_id: str) -> dict[str, tuple[int, bool]]:
    """{card_id: (tcgplayer product id, etched)} for staff matches, so the Scryfall sync keeps them."""
    return {c: (p, bool(e)) for c, p, e in (await db.execute(
        select(TcgcsvUnmatched.card_id, TcgcsvUnmatched.tcgplayer_id, TcgcsvUnmatched.etched).where(
            TcgcsvUnmatched.game_id == game_id, TcgcsvUnmatched.status == "matched",
            TcgcsvUnmatched.card_id.is_not(None)))).all()}
