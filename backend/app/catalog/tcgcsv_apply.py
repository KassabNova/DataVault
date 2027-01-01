"""Apply validated TCGCSV files to the database (E4 R4, R6, R7).

- Riftbound (`catalog_source = tcgcsv`): groups become sets and singles become
  cards, matched by TCGplayer product ID so existing card IDs never change.
- Every game: sealed rows become catalog products; prices go to
  current_price (8 values per subject/finish/source, USD cents).

Each file is applied with a handful of bulk queries (no per-row lookups).
"""
from __future__ import annotations

import json
import re
from collections import OrderedDict
from datetime import datetime

from sqlalchemy import select, text, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.catalog.attributes import cost_from_metadata
from app.catalog.sealed_rules import classify
from app.catalog.treatments import identity
from app.models.card import Card, CardName
from app.models.catalog import CatalogProduct, CurrentPrice
from app.models.game import CardSet, Game
from app.money import to_cents
from app.services.search import CREATE_FTS
from app.tcgcsv.parse import NO_PRICES, Group

FOIL_LABELS = ("foil", "holofoil")
# Columns every game shares; everything else starting with "ext" is game-specific and kept in metadata.
_SHARED_EXT = {"extNumber", "extRarity", "extUPC"}
PRICE_COLUMNS = (("low_cents", "lowPrice"), ("mid_cents", "midPrice"),
                 ("high_cents", "highPrice"), ("market_cents", "marketPrice"))


def finish_of(sub_type: str, is_single: bool) -> str:
    """TCGCSV subTypeName → our finish. Each printing TCGplayer prices apart gets its own finish, so one product's
    rows never overwrite each other: Holofoil ≠ Cold Foil (Lorcana), Rainbow ≠ Cold Foil and 1st vs Unlimited
    Edition (FaB), 1st Edition / Unlimited / Limited (Yu-Gi-Oh), Holofoil ≠ Reverse Holofoil (Pokémon)."""
    if not is_single:
        return "none"
    label = " ".join(sub_type.lower().split())
    first = label.startswith("1st edition")
    for prefix in ("1st edition", "unlimited edition", "unlimited"):
        if label.startswith(prefix):
            label = label[len(prefix):].strip()
            break
    if "etched" in label:
        base = "etched"
    elif "reverse" in label:
        base = "reverse"
    elif "cold" in label:
        base = "cold"
    elif "rainbow" in label:
        base = "rainbow"
    elif label == "limited":
        base = "limited"
    elif any(f in label for f in FOIL_LABELS):
        base = "foil"
    else:
        base = "normal"
    if first:
        return "first" if base == "normal" else f"first_{base}"
    return base


def is_single(row: dict) -> bool:
    """Singles have a collector number or a rarity (tokens have rarity but no number)."""
    return bool(row.get("extNumber") or row.get("extRarity"))


def slug(value: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", value.lower()).strip("-") or "set"


def has_image(row: dict) -> bool:
    """TCGCSV's imageCount is 0 when TCGplayer has no picture; the CDN then
    answers 403 for every size, so we store no URL and the UI shows a card back."""
    return bool(row.get("imageUrl")) and row.get("imageCount", "1") != "0"


def image_sizes(url: str) -> tuple[str | None, str | None, str | None]:
    """TCGCSV gives `<id>_200w.jpg`; the CDN also serves `_400w` and `_in_1000x1000`."""
    if not url:
        return None, None, None
    if "_200w." in url:
        return url, url.replace("_200w.", "_400w."), url.replace("_200w.", "_in_1000x1000.")
    return url, url, url


def _card_fields(r: dict, game_id: str = "riftbound") -> dict:
    small, normal, large = image_sizes(r.get("imageUrl", "") if has_image(r) else "")
    meta = {k: v for k, v in {
        "clean_name": r.get("cleanName"), "rules_text": r.get("extDescription") or r.get("extCardText"),
        "flavor_text": r.get("extFlavorText"), "tcgplayer_url": r.get("url"),
    }.items() if v}
    ext = {k[3:]: v for k, v in r.items() if k.startswith("ext") and k not in _SHARED_EXT and v and v != "None"}
    if ext:
        meta["ext"] = ext                      # every game-specific TCGCSV column (HP, stage, might, ink…)
    split = lambda v: json.dumps([x for x in v.split(";") if x]) if v else None  # noqa: E731
    if game_id == "riftbound":
        card_type, subtypes, colors = r.get("extCardType") or None, split(r.get("extTag", "")), split(r.get("extDomain", ""))
        meta.update({k: v for k, v in {"energy_cost": r.get("extEnergyCost"), "power_cost": r.get("extPowerCost"),
                                        "might": r.get("extMight")}.items() if v})
    elif game_id == "pokemon":
        kind = r.get("extCardType") or ""
        card_type = r.get("extStage") or (kind if kind in ("Item", "Supporter", "Stadium", "Tool", "Energy") else None)
        subtypes, colors = None, split(kind) if kind and kind not in ("Item", "Supporter", "Stadium", "Tool") else None
    else:   # Lorcana, One Piece, Yu-Gi-Oh, FaB, SWU and anything new: the common columns
        first = lambda *ks: next((r[k] for k in ks if r.get(k) and r[k] != "None"), "")  # noqa: E731
        card_type = r.get("extCardType") or None
        colors = split(first("extColor", "extInkType", "extAspect", "extAttribute", "extDomain"))
        subtypes = split(first("extSubtypes", "extClassification", "extTraits", "extClass", "extMonsterType", "extTag"))
    return dict(
        **identity(game_id, r["name"], meta), cost=cost_from_metadata(game_id, meta),
        name_en=r["name"], rarity=r.get("extRarity") or None, card_type=card_type,
        subtypes=subtypes, colors=colors,
        image_url_small=small, image_url_normal=normal, image_url_large=large,
        metadata_=json.dumps(meta) if meta else None,
    )


def clean_name(r: dict) -> str:
    """Pokémon product names end in the number ("Squirtle - 007/165"); the card's name doesn't."""
    name, num = r.get("name") or "", r.get("extNumber") or ""
    return name[: -len(num) - 3].strip() if num and name.endswith(f" - {num}") else name


class TcgcsvApplier:
    def __init__(self) -> None:
        self._set_by_group: dict[int, str] = {}
        self._seen: set[int] = set()  # product IDs present in this run's files
        self._fts_ready = False

    # --- groups -------------------------------------------------------------

    async def apply_groups(self, db: AsyncSession, game: Game, groups: list[Group]) -> None:
        sets = (await db.execute(select(CardSet).where(CardSet.game_id == game.id))).scalars().all()
        by_group = {s.tcgcsv_group_id: s for s in sets if s.tcgcsv_group_id}
        by_name = {s.name.lower(): s for s in sets}
        ids = {s.id for s in sets}
        for g in groups:
            s = by_group.get(g.group_id) or by_name.get(g.name.lower())
            if s is None:
                if game.catalog_source != "tcgcsv":
                    continue  # adapter-managed sets are mapped in E4 task 9
                set_id = f"{game.id}:{slug(g.abbreviation or g.name)}"
                if set_id in ids:
                    set_id = f"{set_id}-{g.group_id}"
                s = CardSet(id=set_id, game_id=game.id, code=slug(g.abbreviation or g.name), name=g.name)
                db.add(s)
                ids.add(set_id)
            s.tcgcsv_group_id = g.group_id
            s.abbreviation = g.abbreviation
            s.published_on = g.published_on
            s.is_supplemental = g.is_supplemental
            if game.catalog_source == "tcgcsv":
                s.name = g.name
                s.released_at = s.released_at or g.published_on
            self._set_by_group[g.group_id] = s.id
        await db.flush()

    # --- products -----------------------------------------------------------

    async def apply_products(self, db: AsyncSession, game: Game, group: Group, rows: list[dict], data_date: str) -> dict:
        stats = {"cards_added": 0, "cards_updated": 0, "cards_delisted": 0, "sealed_added": 0,
                 "sealed_updated": 0, "prices": 0, "singles_unmatched": 0}
        set_id = self._set_by_group.get(group.group_id)
        own_catalog = game.catalog_source == "tcgcsv"
        products: "OrderedDict[int, list[dict]]" = OrderedDict()
        for r in rows:
            if is_single(r):
                r["name"] = clean_name(r)
            products.setdefault(int(r["productId"]), []).append(r)
        pids = list(products)
        self._seen.update(pids)
        now = datetime.utcnow()

        # Bulk lookups for the whole file.
        cards = {c.tcgplayer_id: c for c in (await db.execute(
            select(Card).where(Card.game_id == game.id, Card.tcgplayer_id.in_(pids)))).scalars()} if pids else {}
        etched = {c.tcgplayer_etched_id: c for c in (await db.execute(
            select(Card).where(Card.game_id == game.id, Card.tcgplayer_etched_id.in_(pids)))).scalars()} if pids and not own_catalog else {}
        cards.update({k: v for k, v in etched.items() if k not in cards})   # MTG etched printings have their own TCGplayer product
        catalog = {p.tcgplayer_id: p for p in (await db.execute(
            select(CatalogProduct).where(CatalogProduct.tcgplayer_id.in_(pids)))).scalars()} if pids else {}
        set_cards = (await db.execute(select(Card).where(Card.game_id == game.id, Card.set_id == set_id))).scalars().all() \
            if own_catalog and set_id else []
        numbers = {c.collector_number: c.id for c in set_cards}
        names = {n.card_id: n for n in (await db.execute(select(CardName).where(
            CardName.card_id.in_([c.id for c in cards.values()]), CardName.locale == "en"))).scalars()} if cards else {}
        subject_ids = [c.id for c in cards.values()] + [f"tcg:{pid}" for pid in pids]
        prices = {(p.subject_type, p.subject_id, p.finish): p for p in (await db.execute(select(CurrentPrice).where(
            CurrentPrice.source == "tcgcsv", CurrentPrice.subject_id.in_(subject_ids)))).scalars()}
        set_part = set_id.split(":", 1)[1] if set_id else "unknown"
        taken_ids = {cid for (cid,) in (await db.execute(
            select(Card.id).where(Card.id.like(f"{game.id}:{set_part}:%")))).all()} if own_catalog else set()

        changed: list[Card] = []
        unmatched: dict[int, dict] = {}
        for pid, prows in products.items():
            first = prows[0]
            single = is_single(first)
            if single:
                card = cards.get(pid)
                if own_catalog:
                    added = card is None
                    card = self._upsert_card(db, game, set_id, set_part, pid, first, card, numbers, names, taken_ids)
                    stats["cards_added" if added else "cards_updated"] += 1
                    changed.append(card)
                if card is None:
                    stats["singles_unmatched"] += 1
                    unmatched[pid] = first
                    continue
                subject = ("card", card.id)
            else:
                old_card = cards.get(pid)
                if own_catalog and old_card is not None and old_card.delisted_at is None:
                    old_card.delisted_at = now  # the old adapter stored this sealed product as a card
                    stats["cards_delisted"] += 1
                    changed.append(old_card)
                product = catalog.get(pid)
                stats["sealed_added" if product is None else "sealed_updated"] += 1
                product = self._upsert_product(db, game, set_id, pid, first, product)
                subject = ("product", product.id)
            is_etched = single and pid in etched and cards.get(pid) is etched[pid] and etched[pid].tcgplayer_id != pid
            for r in prows:
                if r.get(NO_PRICES):
                    continue  # the group publishes no prices at all
                fin = "etched" if is_etched else finish_of(r["subTypeName"], single)
                self._upsert_price(db, prices, subject, fin, r, group.group_id, data_date, now)
                stats["prices"] += 1

        await db.flush()
        await self._index(db, changed)
        if not own_catalog:                     # MTG: keep the «Emparejar» review list in step with this file
            from app.catalog import unmatched as unmatched_review
            await unmatched_review.record_group(db, game.id, group.group_id, set_id, unmatched, now)
        return stats

    @staticmethod
    def _upsert_card(db, game, set_id, set_part, pid, r, card, numbers, names, taken_ids) -> Card:
        number = r.get("extNumber") or str(pid)
        fields = _card_fields(r, game.id)
        if card is not None:
            for k, v in fields.items():
                setattr(card, k, v)
            card.delisted_at = None
            # Follow TCGCSV when a product moved set or was renumbered, unless the
            # target number is taken. The card ID never changes.
            if (card.set_id != set_id or card.collector_number != number) and numbers.get(number, card.id) == card.id:
                if card.set_id == set_id:
                    numbers.pop(card.collector_number, None)
                card.set_id = set_id
                card.collector_number = number
                numbers[number] = card.id
            name = names.get(card.id)
            if name is not None:
                name.name = r["name"]
            else:
                db.add(CardName(card_id=card.id, locale="en", name=r["name"]))
            return card

        if number in numbers:
            number = f"{number}#{pid}"  # the same number is already used in this set
        card_id = f"{game.id}:{set_part}:{number}"
        if card_id in taken_ids:
            card_id = f"{card_id}:{pid}"
        card = Card(id=card_id, game_id=game.id, set_id=set_id, collector_number=number, tcgplayer_id=pid,
                    external_ids=json.dumps({"tcg_product_id": pid}), **fields)
        db.add(card)
        db.add(CardName(card_id=card_id, locale="en", name=r["name"]))
        numbers[number] = card_id
        taken_ids.add(card_id)
        return card

    @staticmethod
    def _upsert_product(db, game, set_id, pid, r, product) -> CatalogProduct:
        if product is None:
            product = CatalogProduct(id=f"tcg:{pid}", tcgplayer_id=pid, game_id=game.id, name=r["name"])
            db.add(product)
        product.set_id = set_id
        product.name = r["name"]
        product.clean_name = r.get("cleanName") or None
        product.product_type = classify(game.id, r["name"])
        product.upc = r.get("extUPC") or product.upc
        product.image_url = image_sizes(r.get("imageUrl", ""))[2] if has_image(r) else None
        product.tcgplayer_url = r.get("url") or None
        product.modified_on = r.get("modifiedOn") or None
        product.delisted_at = None
        return product

    @staticmethod
    def _upsert_price(db, prices, subject, finish, r, group_id, data_date, now) -> None:
        key = (subject[0], subject[1], finish)
        values = {name: to_cents(r.get(col)) for name, col in PRICE_COLUMNS}
        row = prices.get(key)
        if row is None:
            row = CurrentPrice(subject_type=subject[0], subject_id=subject[1], finish=finish, source="tcgcsv",
                               finish_label=r.get("subTypeName") or None, fetched_at=now, data_date=data_date,
                               tcgcsv_group_id=group_id, stale=False, **values)
            db.add(row)
            prices[key] = row
            return
        if row.data_date != data_date:  # a new day: the current values become "previous"
            row.prev_low_cents, row.prev_mid_cents = row.low_cents, row.mid_cents
            row.prev_high_cents, row.prev_market_cents = row.high_cents, row.market_cents
            row.prev_fetched_at = row.fetched_at
        for k, v in values.items():
            setattr(row, k, v)
        row.finish_label = r.get("subTypeName") or None
        row.fetched_at = now
        row.data_date = data_date
        row.tcgcsv_group_id = group_id
        row.stale = False

    async def _index(self, db, cards: list[Card]) -> None:
        """Keep the FTS search table in step with added, renamed and delisted cards."""
        if not cards:
            return
        if not self._fts_ready:
            await db.execute(text(CREATE_FTS))
            self._fts_ready = True
        ids = [c.id for c in cards]
        for i in range(0, len(ids), 500):
            chunk = ids[i:i + 500]
            params = {f"p{n}": v for n, v in enumerate(chunk)}
            await db.execute(text(f"DELETE FROM card_search WHERE card_id IN ({', '.join(':' + k for k in params)})"), params)
        live = [{"i": c.id, "n": c.name_en, "g": c.game_id} for c in cards if c.delisted_at is None]
        if live:
            await db.execute(text("INSERT INTO card_search (card_id, name, game_id) VALUES (:i, :n, :g)"), live)

    # --- end of run -----------------------------------------------------------

    async def finalize(self, db: AsyncSession, game: Game) -> dict:
        """Delist cards whose product is in none of this run's files (R6.5).
        Only called when every file succeeded, so a failed download never
        delists anything."""
        if game.catalog_source != "tcgcsv" or not self._seen:
            return {}
        now = datetime.utcnow()
        live = (await db.execute(select(Card).where(
            Card.game_id == game.id, Card.tcgplayer_id.is_not(None), Card.delisted_at.is_(None)))).scalars().all()
        gone = [c for c in live if c.tcgplayer_id not in self._seen]
        for c in gone:
            c.delisted_at = now
        await db.flush()
        await self._index(db, gone)
        return {"cards_delisted": len(gone)}

    # --- failures -----------------------------------------------------------

    async def mark_stale(self, db: AsyncSession, game: Game, group_ids: list[int]) -> None:
        await db.execute(update(CurrentPrice).where(
            CurrentPrice.source == "tcgcsv", CurrentPrice.tcgcsv_group_id.in_(group_ids)).values(stale=True))
