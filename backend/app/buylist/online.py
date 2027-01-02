"""E14 online buylist: offers for /vende, customer quotes, and opening a quote at the counter.

Offers are the counter offers (E6 `offers.quote`, including «Buscamos» bonuses) × `buylist_online_pct`. What leaves
this module for customers never carries a market price or its basis (owner rule: no market prices to customers).
Callers commit.
"""
from __future__ import annotations

from datetime import datetime, timedelta

from sqlalchemy import func, select
from sqlalchemy.sql import visitors

from app.buylist import offers
from app.catalog.games import enabled_game_ids
from app.catalog.query import compile_query
from app.models.card import Card, CardPopularity
from app.models.catalog import CurrentPrice
from app.models.game import CardSet
from app.models.scan import BuylistQuote, BuylistQuoteItem, BuylistWanted, TradeIn
from app.models.sku import Sku
from app.settings_registry import get_setting

from app.services.skus import FINISHES   # every finish we price (reverse holo, cold foil, 1st edition…)
MAX_LINES = 200
PAGE = 24


class QuoteError(ValueError):
    pass


def _uses_sku(cond) -> bool:
    return any(getattr(el, "table", None) is Sku.__table__ for el in visitors.iterate(cond))


async def _online_pct(db) -> int:
    return int(await get_setting(db, "buylist_online_pct"))


async def offer(db, card_id: str, finish: str = "normal", condition: str = "NM", language: str = "en") -> dict:
    """Public offer for one card + finish + condition + language. Raises LookupError / ValueError like offers.quote."""
    if finish not in FINISHES:
        raise ValueError(f"acabado inválido: {finish}")
    q = await offers.quote(db, card_id, condition, language, finish)
    pct, step = await _online_pct(db), int(await get_setting(db, "buylist_round_cents"))
    cash = q.suggested_cents * pct // 100
    cash -= cash % step
    cap = int(await get_setting(db, "buylist_max_per_card"))
    if q.wanted_qty:
        cap = min(cap, q.wanted_qty)
    return {"card_id": card_id, "finish": finish, "condition": condition.upper(), "language": language.lower(),
            "offer_cents": cash,
            "credit_offer_cents": offers.credit_total(cash, 100 if q.full_market else int(await get_setting(db, "buylist_credit_bonus_pct"))),
            "full_market": q.full_market,
            "flagged": cash >= int(await get_setting(db, "buylist_flag_cents")) > 0, "excluded_reason": q.excluded_reason,
            "wanted_bonus_pct": q.wanted_bonus_pct or 0, "max_quantity": cap}


async def _finishes(db, card_ids: list[str]) -> dict[str, list[str]]:
    out: dict[str, set[str]] = {}
    for cid, fin in (await db.execute(select(CurrentPrice.subject_id, CurrentPrice.finish).where(
            CurrentPrice.subject_type == "card", CurrentPrice.subject_id.in_(card_ids),
            CurrentPrice.finish.in_(FINISHES)).distinct())).all():
        out.setdefault(cid, set()).add(fin)
    return {c: sorted(f, key=FINISHES.index) for c, f in out.items()}


async def _tiles(db, cards: list[Card], condition: str, language: str) -> list[dict]:
    fins = await _finishes(db, [c.id for c in cards])
    sets = {s.id: s for s in (await db.execute(select(CardSet).where(CardSet.id.in_({c.set_id for c in cards})))).scalars()}
    out = []
    for c in cards:
        s = sets.get(c.set_id)
        options = []
        for f in fins.get(c.id, []):
            o = await offer(db, c.id, f, condition, language)
            options.append({k: o[k] for k in ("finish", "offer_cents", "credit_offer_cents", "flagged", "excluded_reason",
                                              "wanted_bonus_pct", "full_market", "max_quantity")})
        if not options:
            continue
        out.append({"card_id": c.id, "name": c.name_en, "game_id": c.game_id, "set_id": c.set_id,
                    "set_name": s.name if s else None, "set_code": s.code if s else None, "number": c.collector_number,
                    "rarity": c.rarity, "image": c.local_normal or c.image_url_normal or c.image_url_small,
                    "slug": c.slug, "options": options})
    return out


async def search(db, q: str | None, game: str | None, condition: str = "NM", language: str = "en", page: int = 1) -> dict:
    """Cards with an offer. No text: the «Buscamos» cards first, then the most popular."""
    enabled = await enabled_game_ids(db)
    where = [Card.game_id.in_(enabled), Card.delisted_at.is_(None)]
    if game:
        where.append(Card.game_id == game)
    unknown: list = []
    wanted_rows = (await db.execute(select(BuylistWanted))).scalars().all()
    if q and q.strip():
        cond, unknown = compile_query(q, game)
        if cond is not None and not _uses_sku(cond):
            where.append(cond)
        elif cond is not None:
            unknown = [*unknown, "is:/cond:/price:/lang:"]
        order = [func.coalesce(CardPopularity.score, 0).desc(), Card.name_en]
        stmt = select(Card).outerjoin(CardPopularity, CardPopularity.card_id == Card.id).where(*where)
    else:
        wanted_cards = [w.card_id for w in wanted_rows if w.card_id]
        wanted_sets = [w.set_id for w in wanted_rows if w.set_id]
        is_wanted = Card.id.in_(wanted_cards) | Card.set_id.in_(wanted_sets) if wanted_rows else None
        order = ([is_wanted.desc()] if is_wanted is not None else []) + [func.coalesce(CardPopularity.score, 0).desc(), Card.name_en]
        stmt = select(Card).outerjoin(CardPopularity, CardPopularity.card_id == Card.id).where(*where)
    rows = (await db.execute(stmt.order_by(*order).offset((max(page, 1) - 1) * PAGE).limit(PAGE + 1))).scalars().all()
    return {"items": await _tiles(db, rows[:PAGE], condition.upper(), language.lower()), "page": page,
            "has_more": len(rows) > PAGE, "unknown": unknown}


# --- quotes ---------------------------------------------------------------

async def _priced_lines(db, lines: list[dict]) -> list[dict]:
    if not lines:
        raise QuoteError("la lista está vacía")
    if len(lines) > MAX_LINES:
        raise QuoteError(f"máximo {MAX_LINES} renglones")
    out, per_card, caps = [], {}, {}
    for ln in lines:
        qty = int(ln.get("quantity") or 0)
        if qty < 1:
            raise QuoteError("la cantidad debe ser al menos 1")
        try:
            o = await offer(db, ln["card_id"], ln.get("finish") or "normal", ln.get("condition") or "NM", ln.get("language") or "en")
        except LookupError:
            raise QuoteError(f"carta no encontrada: {ln.get('card_id')}") from None
        except ValueError as e:
            raise QuoteError(str(e)) from None
        if o["excluded_reason"] or not o["offer_cents"]:
            raise QuoteError(f"no compramos {ln['card_id']}" + (f": {o['excluded_reason']}" if o["excluded_reason"] else ""))
        per_card[ln["card_id"]] = per_card.get(ln["card_id"], 0) + qty
        caps[ln["card_id"]] = o["max_quantity"]
        out.append({**o, "quantity": qty})
    over = [c for c, n in per_card.items() if n > caps[c]]
    if over:
        raise QuoteError(f"máximo {caps[over[0]]} copias de {over[0]}")
    return out


async def create_quote(db, customer, lines: list[dict], note: str | None = None, now: datetime | None = None) -> BuylistQuote:
    now = now or datetime.utcnow()
    if not await get_setting(db, "buylist_online_enabled"):
        raise QuoteError("las compras en línea están en pausa")
    since = now - timedelta(days=1)
    n = (await db.execute(select(func.count()).select_from(BuylistQuote).where(
        BuylistQuote.customer_id == customer.id, BuylistQuote.created_at >= since))).scalar()
    if n >= int(await get_setting(db, "buylist_quotes_per_day")):
        raise QuoteError("ya enviaste varias cotizaciones hoy; intenta mañana")
    priced = await _priced_lines(db, lines)
    cash = sum(p["offer_cents"] * p["quantity"] for p in priced)
    quote = BuylistQuote(customer_id=customer.id, status="sent", note=(note or "").strip()[:500] or None,
                         valid_until=now + timedelta(days=int(await get_setting(db, "buylist_quote_days"))),
                         cash_total_cents=cash,
                         credit_total_cents=sum(p["credit_offer_cents"] * p["quantity"] for p in priced),
                         created_at=now, updated_at=now)
    db.add(quote)
    await db.flush()
    for seq, p in enumerate(priced):
        db.add(BuylistQuoteItem(quote_id=quote.id, seq=seq, card_id=p["card_id"], finish=p["finish"], condition=p["condition"],
                                language=p["language"], quantity=p["quantity"], offer_cents=p["offer_cents"]))
    await db.flush()
    return quote


async def items(db, quote_id: int) -> list[BuylistQuoteItem]:
    return list((await db.execute(select(BuylistQuoteItem).where(BuylistQuoteItem.quote_id == quote_id)
                                  .order_by(BuylistQuoteItem.seq))).scalars())


async def to_dict(db, quote: BuylistQuote, staff: bool = False, now: datetime | None = None) -> dict:
    now = now or datetime.utcnow()
    its = await items(db, quote.id)
    cards = {c.id: c for c in (await db.execute(select(Card).where(Card.id.in_([i.card_id for i in its])))).scalars()}
    sets = {s.id: s for s in (await db.execute(select(CardSet).where(CardSet.id.in_({c.set_id for c in cards.values()})))).scalars()}
    lines = []
    for i in its:
        c = cards.get(i.card_id)
        s = sets.get(c.set_id) if c else None
        d = {"card_id": i.card_id, "name": c.name_en if c else i.card_id, "set_code": s.code if s else None,
             "set_name": s.name if s else None, "number": c.collector_number if c else None,
             "image": (c.local_thumb or c.image_url_small) if c else None, "slug": c.slug if c else None,
             "finish": i.finish, "condition": i.condition, "language": i.language, "quantity": i.quantity,
             "offer_cents": i.offer_cents}
        if staff:        # today's online offer, so staff can compare (still no market price on this screen's line)
            try:
                d["today_offer_cents"] = (await offer(db, i.card_id, i.finish, i.condition, i.language))["offer_cents"]
            except (LookupError, ValueError):
                d["today_offer_cents"] = None
        lines.append(d)
    out = {"id": quote.id, "status": quote.status, "valid_until": quote.valid_until.isoformat(),
           "valid": quote.status in ("sent", "opened") and quote.valid_until >= now,
           "cash_total_cents": quote.cash_total_cents, "credit_total_cents": quote.credit_total_cents,
           "units": sum(i.quantity for i in its), "note": quote.note, "trade_in_id": quote.trade_in_id,
           "created_at": quote.created_at.isoformat() if quote.created_at else None, "lines": lines}
    if staff:
        from app.models.customer import Customer
        cu = await db.get(Customer, quote.customer_id)
        out["customer"] = {"id": cu.id, "name": cu.name, "email": cu.email} if cu else None
    return out


async def cancel_by_customer(db, quote: BuylistQuote) -> BuylistQuote:
    if quote.status != "sent":
        raise QuoteError("esta cotización ya no se puede cancelar")
    quote.status, quote.updated_at = "cancelled", datetime.utcnow()
    await db.flush()
    return quote


async def open_at_counter(db, quote: BuylistQuote, staff_id: int | None, now: datetime | None = None) -> TradeIn:
    """A trade-in draft with the quote's lines. While the quote is valid each line keeps its quoted offer
    (staff can change it after checking the cards); after it, today's offers apply."""
    from app.services import trade_ins as svc
    now = now or datetime.utcnow()
    if quote.trade_in_id:
        t = await db.get(TradeIn, quote.trade_in_id)
        if t is not None and t.status == "draft":
            return t
    if quote.status not in ("sent", "opened"):
        raise QuoteError(f"la cotización #{quote.id} está {quote.status}")
    valid = quote.valid_until >= now
    trade = await svc.create_draft(db, staff_id)
    trade.quote_id = quote.id
    lines = [svc.LineIn(card_id=i.card_id, quantity=i.quantity, condition=i.condition, language=i.language,
                        finish=i.finish, offer_cents=i.offer_cents if valid else None) for i in await items(db, quote.id)]
    await svc.update_draft(db, trade, lines, customer_id=quote.customer_id, notes=f"Cotización en línea #{quote.id}",
                           fields={"customer_id", "notes"})
    quote.status, quote.trade_in_id, quote.updated_at = "opened", trade.id, now
    await db.flush()
    return trade


async def trade_closed(db, trade: TradeIn, accepted: bool, now: datetime | None = None) -> None:
    """Called when a trade-in opened from a quote is accepted or cancelled."""
    if not trade.quote_id:
        return
    quote = await db.get(BuylistQuote, trade.quote_id)
    if quote is None:
        return
    now = now or datetime.utcnow()
    if accepted:
        quote.status = "accepted"
    else:
        quote.status, quote.trade_in_id = ("sent" if quote.valid_until >= now else "expired"), None
    quote.updated_at = now
    await db.flush()


async def expire(db, now: datetime | None = None) -> int:
    now = now or datetime.utcnow()
    rows = (await db.execute(select(BuylistQuote).where(BuylistQuote.status == "sent",
                                                        BuylistQuote.valid_until < now))).scalars().all()
    for q in rows:
        q.status, q.updated_at = "expired", now
    await db.flush()
    return len(rows)
