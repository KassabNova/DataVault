"""MTG from Scryfall (E4 task 8, R8.1–R8.3).

From the `default_cards` bulk file (gzipped JSON Lines today, a JSON array before; `iter_bulk_cards` reads
both): every existing MTG card gets its `tcgplayer_id` / `tcgplayer_etched_id`, and `current_price` gets
Scryfall's market prices (`usd` → normal, `usd_foil` → foil, `usd_etched` → etched, source `scryfall`).
With the TCGplayer ids set, the daily TCGCSV run then adds TCGCSV prices for the same cards (secondary)
and MTG sealed products. Coverage (cards with / without an id, by layout) is returned for the games panel."""
from __future__ import annotations

from collections import Counter
from datetime import datetime, timedelta
from decimal import Decimal, InvalidOperation

from sqlalchemy import select, text

from app.catalog.treatments import identity
from app.models.card import Card

GAME_ID = "mtg"
SKIP_LAYOUTS = ("art_series",)
FINISHES = (("usd", "normal"), ("usd_foil", "foil"), ("usd_etched", "etched"))
STALE_AFTER_DAYS = 3

_UPSERT = text("""
INSERT INTO current_price (subject_type, subject_id, finish, source, market_cents, currency, fetched_at, data_date, stale)
VALUES ('card', :sid, :finish, 'scryfall', :cents, 'USD', :now, :day, 0)
ON CONFLICT (subject_type, subject_id, finish, source) DO UPDATE SET
  prev_market_cents = CASE WHEN current_price.data_date IS NOT excluded.data_date THEN current_price.market_cents ELSE current_price.prev_market_cents END,
  prev_fetched_at   = CASE WHEN current_price.data_date IS NOT excluded.data_date THEN current_price.fetched_at ELSE current_price.prev_fetched_at END,
  market_cents = excluded.market_cents, fetched_at = excluded.fetched_at, data_date = excluded.data_date, stale = 0
""")
_SET_LOOK = text("UPDATE card SET treatment = :treatment, treatment_tags = :treatment_tags, print_group = :print_group WHERE id = :id")
# E7: double-faced layouts get both faces mirrored; the layout is kept in card.metadata
DFC_LAYOUTS = ("transform", "modal_dfc", "double_faced_token", "reversible_card")
_SET_META = text("UPDATE card SET metadata = :meta, cost = :cost WHERE id = :id")


def search_fields(c: dict) -> dict:
    """E13 R2c: what the Scryfall-style search needs, kept in card.metadata (layout also drives E7 back faces)."""
    faces = c.get("card_faces") or []
    def pick(k):
        v = c.get(k)
        if v is None and faces:
            vals = [f.get(k) for f in faces if f.get(k) is not None]
            v = " // ".join(vals) if vals and isinstance(vals[0], str) and k == "oracle_text" else (vals[0] if vals else None)
        return v
    out = {"layout": c.get("layout"), "oracle_text": pick("oracle_text"), "keywords": c.get("keywords") or None,
           "color_identity": c.get("color_identity"), "power": pick("power"), "toughness": pick("toughness"),
           "loyalty": pick("loyalty"),
           "legal": sorted(f for f, v in (c.get("legalities") or {}).items() if v in ("legal", "restricted")) or None}
    if not c.get("colors") and faces:
        out["face_colors"] = sorted({x for f in faces for x in (f.get("colors") or [])}) or None
    return {k: v for k, v in out.items() if v not in (None, "", [])}
_SET_IDS = text("UPDATE card SET tcgplayer_id = :t, tcgplayer_etched_id = :e WHERE id = :id")
# tcgplayer_id is unique per game: free an id held by another card before giving it to this one
_FREE = text("UPDATE card SET tcgplayer_id = NULL WHERE game_id = 'mtg' AND tcgplayer_id = :t AND id != :id")


def _cents(v) -> int | None:
    if v in (None, ""):
        return None
    try:
        return int((Decimal(str(v)) * 100).quantize(Decimal("1")))
    except InvalidOperation:
        return None


async def apply_bulk(db, cards, now: datetime | None = None, batch: int = 2000) -> dict:
    """`cards`: iterable of Scryfall card dicts. Caller commits."""
    now = now or datetime.utcnow()
    day = now.date().isoformat()
    metas = {cid: (m, cost) for cid, m, cost in (await db.execute(
        select(Card.id, Card.metadata_, Card.cost).where(Card.game_id == GAME_ID))).all()}
    looks = {cid: (t, tt, g) for cid, t, tt, g in (await db.execute(
        select(Card.id, Card.treatment, Card.treatment_tags, Card.print_group).where(Card.game_id == GAME_ID))).all()}
    known = set(looks)
    look_rows: list[dict] = []
    layout_rows: list[dict] = []
    stats = {"seen": 0, "known": 0, "with_tcgplayer_id": 0, "with_etched_id": 0, "prices": 0, "ids_changed": 0, "shared_ids": 0}
    missing_by_layout: Counter = Counter()
    id_rows: list[dict] = []
    price_rows: list[dict] = []
    taken_t: set[int] = set()
    from app.catalog.unmatched import manual_ids
    manual = await manual_ids(db, GAME_ID)

    async def flush():
        nonlocal price_rows
        if price_rows:
            await db.execute(_UPSERT, price_rows)
        price_rows = []

    for c in cards:
        if c.get("digital") or c.get("layout") in SKIP_LAYOUTS:
            continue
        stats["seen"] += 1
        cid = f"{GAME_ID}:{c['set']}:{c['collector_number']}"
        if cid not in known:
            continue
        stats["known"] += 1
        look = identity(GAME_ID, c.get("name") or "", None, oracle_id=c.get("oracle_id")
                        or ((c.get("card_faces") or [{}])[0].get("oracle_id")), scryfall=c)
        import json as _json
        meta = _json.dumps(search_fields(c), sort_keys=True)
        cmc = c.get("cmc")
        cost = float(cmc) if isinstance(cmc, (int, float)) else None
        if metas.get(cid) != (meta, cost):
            layout_rows.append({"id": cid, "meta": meta, "cost": cost})
        if looks[cid] != (look["treatment"], look["treatment_tags"], look["print_group"]):
            look_rows.append({"id": cid, **look})
        t, e = c.get("tcgplayer_id"), c.get("tcgplayer_etched_id")
        if cid in manual:                      # a staff match («Emparejar») fills what Scryfall leaves empty
            mp, m_etched = manual[cid]
            if m_etched and e is None:
                e = mp
            elif not m_etched and t is None and mp not in taken_t:
                t = mp
        if t is not None and t in taken_t:     # Scryfall maps a few printings to the same TCGplayer product: first one keeps it
            stats["shared_ids"] += 1
            t = None
        if t is not None:
            taken_t.add(t)
        stats["with_tcgplayer_id"] += t is not None
        stats["with_etched_id"] += e is not None
        if t is None and e is None:
            missing_by_layout[c.get("layout") or "?"] += 1
        id_rows.append({"id": cid, "t": t, "e": e})
        prices = c.get("prices") or {}
        for key, finish in FINISHES:
            cents = _cents(prices.get(key))
            if cents is not None:
                price_rows.append({"sid": cid, "finish": finish, "cents": cents, "now": now, "day": day})
                stats["prices"] += 1
        if len(price_rows) >= batch:
            await flush()
    await flush()
    current = {cid: (t, e) for cid, t, e in (await db.execute(select(Card.id, Card.tcgplayer_id, Card.tcgplayer_etched_id)
                                                               .where(Card.game_id == GAME_ID))).all()}
    changed = [r for r in id_rows if current.get(r["id"]) != (r["t"], r["e"])]
    for i in range(0, len(changed), batch):                 # all frees first, then all sets (ids can swap between cards)
        part = [r for r in changed[i:i + batch] if r["t"] is not None]
        if part:
            await db.execute(_FREE, part)
    for i in range(0, len(changed), batch):
        await db.execute(_SET_IDS, changed[i:i + batch])
    stats["ids_changed"] = len(changed)
    for i in range(0, len(look_rows), batch):
        await db.execute(_SET_LOOK, look_rows[i:i + batch])
    stats["looks_changed"] = len(look_rows)
    for i in range(0, len(layout_rows), batch):
        await db.execute(_SET_META, layout_rows[i:i + batch])
    stats["search_fields_changed"] = len(layout_rows)
    res = await db.execute(text("UPDATE current_price SET stale = 1 WHERE source = 'scryfall' AND stale = 0 AND fetched_at < :t"),
                           {"t": now - timedelta(days=STALE_AFTER_DAYS)})
    stats["stale_marked"] = res.rowcount or 0
    stats["missing_ids_by_layout"] = dict(missing_by_layout.most_common())
    stats["coverage_pct"] = round(100 * stats["with_tcgplayer_id"] / stats["known"], 1) if stats["known"] else 0.0
    return stats
