"""SKU service (E1 R1, R4.3, R10, R11): create, describe, search, suggest prices.
Stock changes go through app.services.inventory."""
from __future__ import annotations

import uuid
from decimal import Decimal

from sqlalchemy import func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.card import Card
from app.models.catalog import CatalogProduct, CurrentPrice
from app.models.game import Game
from app.models.sku import Sku, SkuBarcode, SkuCategory, TaxCategory
from app.pos.tax import shelf_from_net, split_tax, suggested_price
from app.money import apply_rate
from app.pricing.effective import pick
from app.services import inventory
from app.services.pricing import get_applicable_rule
from app.settings_registry import get_setting

CONDITIONS = ("NM", "LP", "MP", "HP", "DMG")
FINISHES = ("normal", "foil", "etched", "reverse", "cold", "rainbow", "limited",
            "first", "first_foil", "first_cold", "first_rainbow")
# E11 R5: finishes that get the foil sheen on the shop (1st Edition and Limited alone are not foil)
FOIL_FINISHES = frozenset({"foil", "etched", "reverse", "cold", "rainbow", "first_foil", "first_cold", "first_rainbow"})   # see tcgcsv_apply.finish_of
FINISH_LABEL = {"foil": "Foil", "etched": "Etched", "reverse": "Reverse Holo", "cold": "Cold Foil", "rainbow": "Rainbow Foil",
                "limited": "Limited", "first": "1st Edition", "first_foil": "1st Ed. Foil", "first_cold": "1st Ed. Cold Foil",
                "first_rainbow": "1st Ed. Rainbow Foil"}
LANG_LABEL = {"en": "EN", "es": "ES", "ja": "JP", "jp": "JP", "fr": "FR", "de": "DE", "it": "IT", "pt": "PT",
              "ko": "KO", "zh": "ZH"}
DEFAULT_SELL_MULTIPLIER = Decimal("1.10")


class SkuError(ValueError):
    pass


class DuplicateSingle(SkuError):
    def __init__(self, sku_id: int, message: str | None = None):
        super().__init__(message or f"this card, condition, language and finish is already SKU {sku_id}")
        self.sku_id = sku_id


async def tax_for(db: AsyncSession, sku: Sku) -> TaxCategory:
    tax_id = sku.tax_category_id
    if tax_id is None:
        tax_id = (await db.get(SkuCategory, sku.category_id)).default_tax_category_id
    return await db.get(TaxCategory, tax_id)


def single_name(card_name: str, condition: str, language: str, finish: str, card=None) -> str:
    """«Sheoldred, the Apocalypse · DMU 369 · Showcase · Phyrexian · NM · EN · Foil». With `card`, the printing (set code,
    collector number, treatment) goes after the name so two printings of one card never look alike (Caja, tickets)."""
    printing = ""
    if card is not None:
        from app.catalog.treatments import split_name
        card_name = split_name(card.game_id, card.name_en)[0] or card.name_en
        code = (card.set_id or "").split(":", 1)[-1].upper()
        printing = f" · {code} {card.collector_number}".rstrip() + (f" · {card.treatment}" if card.treatment else "")
    name = f"{card_name}{printing} · {condition} · {LANG_LABEL.get(language, language.upper())}"
    return name + (f" · {FINISH_LABEL[finish]}" if finish in FINISH_LABEL else "")


async def rename_singles(db) -> int:
    """Rewrite every single SKU's name with its printing (run once after the naming change; idempotent). Caller commits."""
    from app.models.card import Card
    n = 0
    for sku, card in (await db.execute(select(Sku, Card).join(Card, Card.id == Sku.card_id))).all():
        name = single_name(card.name_en, sku.condition, sku.language, sku.finish, card) + marks_suffix(sku.marks or "")
        if sku.name != name:
            sku.name, n = name, n + 1
    await db.flush()
    return n


async def _resolve_price(db, tax: TaxCategory, shelf_price_cents: int | None, net_price_cents: int | None) -> int | None:
    if shelf_price_cents is not None and net_price_cents is not None:
        raise SkuError("give either shelf_price_cents or net_price_cents, not both")
    if net_price_cents is not None:
        if tax.price_mode != "add":
            raise SkuError("a pre-tax price only makes sense for tax categories where IVA is added")
        return shelf_from_net(net_price_cents, tax.rate_bp)
    return shelf_price_cents


async def create_sku(db: AsyncSession, data: dict) -> Sku:
    """data keys: source (scratch|card|catalog_product), category_id, name, card_id, condition,
    language, finish, catalog_product_id, tax_category_id, shelf_price_cents, net_price_cents,
    cost_cents, tracked, low_stock_threshold, barcodes, quantity, available_online, image_url,
    quick_button, quick_sort, notes, game_id."""
    source = data.get("source", "scratch")
    _check_pricing(data)
    fields: dict = {k: data.get(k) for k in ("tax_category_id", "low_stock_threshold", "image_url", "notes",
                                            "quick_sort", "price_basis", "markup_bp", "lead_time_days", "subtype")}
    fields["made_to_order"] = bool(data.get("made_to_order", False))
    fields["available_online"] = bool(data.get("available_online", False))
    fields["quick_button"] = bool(data.get("quick_button", False))
    barcodes = [b.strip() for b in data.get("barcodes") or [] if b and b.strip()]

    if source == "card":
        card = await db.get(Card, data.get("card_id"))
        if card is None:
            raise SkuError("card not found")
        condition = (data.get("condition") or "NM").upper()
        language = (data.get("language") or "en").lower()
        finish = (data.get("finish") or "normal").lower()
        if condition not in CONDITIONS or finish not in FINISHES:
            raise SkuError("invalid condition or finish")
        marks = norm_marks(data.get("marks"))
        existing = (await db.execute(select(Sku.id).where(
            Sku.card_id == card.id, Sku.condition == condition, Sku.language == language, Sku.finish == finish,
            Sku.marks == marks))).scalar()
        if existing:
            raise DuplicateSingle(existing)
        fields.update(category_id="single", name=single_name(card.name_en, condition, language, finish, card) + marks_suffix(marks),
                      game_id=card.game_id, card_id=card.id, condition=condition, language=language, finish=finish,
                      marks=marks, tracked=True)
    elif source == "catalog_product":
        product = await db.get(CatalogProduct, data.get("catalog_product_id"))
        if product is None:
            raise SkuError("catalog product not found")
        existing = (await db.execute(select(Sku.id, Sku.code).where(Sku.catalog_product_id == product.id,
                                                                    Sku.active.is_(True)))).first()
        if existing and not data.get("allow_duplicate"):
            raise DuplicateSingle(existing.id, f"este producto ya existe como {existing.code}; ábrelo y recibe mercancía ahí")
        fields.update(category_id=data.get("category_id") or "sealed", name=data.get("name") or product.name,
                      game_id=product.game_id, catalog_product_id=product.id,
                      image_url=data.get("image_url") or product.image_url,
                      tracked=data.get("tracked", True))
        if product.upc and product.upc not in barcodes:
            barcodes.append(product.upc)
    elif source == "scratch":
        if not data.get("name") or not data.get("category_id"):
            raise SkuError("name and category are required")
        if data["category_id"] == "single":
            raise SkuError("singles are created from a card (source = card)")
        category = await db.get(SkuCategory, data["category_id"])
        if category is None:
            raise SkuError("unknown category")
        fields.update(category_id=category.id, name=data["name"].strip(), game_id=data.get("game_id"),
                      tracked=data.get("tracked", category.tracked_default))
    else:
        raise SkuError("source must be scratch, card or catalog_product")

    if fields.get("tax_category_id") and await db.get(TaxCategory, fields["tax_category_id"]) is None:
        raise SkuError("unknown tax category")
    sku = Sku(code=f"tmp-{uuid.uuid4().hex}", quantity=0, reserved_quantity=0, **fields)
    sku.shelf_price_cents = await _resolve_price(db, await tax_for(db, sku), data.get("shelf_price_cents"),
                                                 data.get("net_price_cents"))
    db.add(sku)
    await db.flush()
    from app.catalog.slugs import fill_products   # E13 readable /producto/<slug>
    await fill_products(db)
    await db.flush()
    from app.catalog.sku_codes import next_code
    sku.code = await next_code(db, sku.category_id, sku.game_id)
    for b in barcodes:
        await add_barcode(db, sku.id, b)
    qty = int(data.get("quantity") or 0)
    if qty:
        if not sku.tracked:
            raise SkuError("untracked SKUs have no stock")
        await inventory.receive(db, sku.id, qty, unit_cost_cents=data.get("cost_cents"), ref_type="sku_create")
    elif data.get("cost_cents") is not None:
        sku.cost_cents = data["cost_cents"]
    await db.flush()
    await db.refresh(sku)
    return sku


async def add_barcode(db: AsyncSession, sku_id: int, barcode: str) -> None:
    owner = await db.get(SkuBarcode, barcode)
    if owner is not None and owner.sku_id != sku_id:
        raise SkuError(f"barcode {barcode} already belongs to SKU {owner.sku_id}")
    if owner is None:
        db.add(SkuBarcode(barcode=barcode, sku_id=sku_id))


EDITABLE = {"name", "tax_category_id", "price_basis", "markup_bp", "made_to_order", "lead_time_days", "subtype", "shelf_price_cents", "low_stock_threshold", "available_online",
            "online_quantity", "image_url", "active", "quick_button", "quick_sort", "notes", "category_id"}


def _check_pricing(data: dict) -> None:
    if data.get("subtype") not in (None, "inserto", "organizador", "pieza"):
        raise SkuError("subtype must be inserto, organizador or pieza")
    lt = data.get("lead_time_days")
    if lt is not None and (not isinstance(lt, int) or isinstance(lt, bool) or not 0 <= lt <= 120):
        raise SkuError("lead_time_days must be 0 to 120")
    if data.get("price_basis") not in (None, "market", "cost"):
        raise SkuError("price_basis must be market or cost")
    m = data.get("markup_bp")
    if m is not None and (not isinstance(m, int) or isinstance(m, bool) or not -9000 <= m <= 100000):
        raise SkuError("markup_bp must be a whole number from -9000 to 100000")


MARKS = ("altered", "signed")      # E15: a signed or altered copy is its own SKU, graded by physical condition


def norm_marks(value) -> str:
    """List or comma string → sorted comma string of known marks ("" = none)."""
    items = value.split(",") if isinstance(value, str) else (value or [])
    out = sorted({m.strip().lower() for m in items if m and m.strip()})
    bad = [m for m in out if m not in MARKS]
    if bad:
        raise SkuError(f"marca desconocida: {', '.join(bad)}")
    return ",".join(out)


def marks_suffix(marks: str) -> str:
    from app.catalog.conditions import MARKS as LABELS
    return "".join(f" · {LABELS[m]}" for m in marks.split(",") if m)


async def update_sku(db: AsyncSession, sku: Sku, data: dict) -> Sku:
    if "marks" in data:
        if not sku.card_id:
            raise SkuError("solo las cartas sueltas llevan marca")
        marks = norm_marks(data.pop("marks"))
        if marks != sku.marks:
            dup = (await db.execute(select(Sku.id).where(
                Sku.card_id == sku.card_id, Sku.condition == sku.condition, Sku.language == sku.language,
                Sku.finish == sku.finish, Sku.marks == marks, Sku.id != sku.id))).scalar()
            if dup:
                raise SkuError(f"ya existe esa carta con esa marca (SKU {dup})")
            old = marks_suffix(sku.marks)
            base = sku.name[: -len(old)] if old and sku.name.endswith(old) else sku.name
            sku.marks, sku.name = marks, base + marks_suffix(marks)
    unknown = set(data) - EDITABLE - {"net_price_cents", "barcodes"}
    if unknown:
        raise SkuError(f"not editable: {', '.join(sorted(unknown))}")
    if sku.card_id and "category_id" in data and data["category_id"] != "single":
        raise SkuError("a single stays in the single category")
    if not sku.card_id and data.get("category_id") == "single":
        raise SkuError("only card SKUs can be singles")
    _check_pricing(data)
    if data.get("tax_category_id") and await db.get(TaxCategory, data["tax_category_id"]) is None:
        raise SkuError("unknown tax category")
    for k in EDITABLE & set(data):
        if k != "shelf_price_cents":
            setattr(sku, k, data[k])
    if "shelf_price_cents" in data or "net_price_cents" in data:
        sku.shelf_price_cents = await _resolve_price(db, await tax_for(db, sku), data.get("shelf_price_cents"),
                                                     data.get("net_price_cents"))
    if sku.online_quantity is not None and sku.online_quantity > sku.quantity:
        raise SkuError("online quantity can't exceed stock")
    if "barcodes" in data:
        current = {b.barcode for b in (await db.execute(select(SkuBarcode).where(SkuBarcode.sku_id == sku.id))).scalars()}
        wanted = {b.strip() for b in data["barcodes"] or [] if b and b.strip()}
        for b in current - wanted:
            await db.delete(await db.get(SkuBarcode, b))
        for b in wanted - current:
            await add_barcode(db, sku.id, b)
    await db.flush()
    return sku


async def describe(db: AsyncSession, skus: list[Sku]) -> list[dict]:
    """API shape, with tax, sellable quantity and barcodes, in a few queries."""
    if not skus:
        return []
    taxes = {t.id: t for t in (await db.execute(select(TaxCategory))).scalars()}
    cats = {c.id: c for c in (await db.execute(select(SkuCategory))).scalars()}
    codes: dict[int, list[str]] = {}
    for b in (await db.execute(select(SkuBarcode).where(SkuBarcode.sku_id.in_([s.id for s in skus])))).scalars():
        codes.setdefault(b.sku_id, []).append(b.barcode)
    card_images = {}
    card_ids = [s.card_id for s in skus if s.card_id]
    if card_ids:
        card_images = dict((await db.execute(select(Card.id, func.coalesce(Card.local_thumb, Card.image_url_small)).where(Card.id.in_(card_ids)))).all())
    pids = [s.catalog_product_id for s in skus if s.catalog_product_id]
    product_local = dict((await db.execute(select(CatalogProduct.id, CatalogProduct.local_image).where(
        CatalogProduct.id.in_(pids), CatalogProduct.local_image.is_not(None)))).all()) if pids else {}
    out = []
    for s in skus:
        tax = taxes[s.tax_category_id or cats[s.category_id].default_tax_category_id]
        net, tax_cents = split_tax(s.shelf_price_cents, tax.rate_bp) if s.shelf_price_cents is not None else (None, None)
        out.append({
            "id": s.id, "code": s.code, "category_id": s.category_id, "name": s.name, "game_id": s.game_id,
            "card_id": s.card_id, "condition": s.condition, "language": s.language, "finish": s.finish,
            "marks": [m for m in (s.marks or "").split(",") if m],
            "catalog_product_id": s.catalog_product_id,
            "tax": {"id": tax.id, "name": tax.name, "rate_bp": tax.rate_bp, "price_mode": tax.price_mode,
                    "overridden": s.tax_category_id is not None},
            "shelf_price_cents": s.shelf_price_cents, "net_price_cents": net, "tax_cents": tax_cents,
            "cost_cents": s.cost_cents, "price_basis": s.price_basis, "markup_bp": s.markup_bp,
            "made_to_order": s.made_to_order, "lead_time_days": s.lead_time_days, "subtype": s.subtype, "quantity": s.quantity, "reserved_quantity": s.reserved_quantity,
            "sellable": s.quantity - s.reserved_quantity if s.tracked else None, "tracked": s.tracked,
            "low_stock_threshold": s.low_stock_threshold,
            "low_stock": bool(s.tracked and s.low_stock_threshold is not None and s.quantity <= s.low_stock_threshold),
            "available_online": s.available_online, "online_quantity": s.online_quantity,
            "image_url": sku_image(s, product_local) or card_images.get(s.card_id), "active": s.active,
            "quick_button": s.quick_button, "quick_sort": s.quick_sort, "notes": s.notes,
            "barcodes": sorted(codes.get(s.id, [])),
        })
    singles = [o["id"] for o in out if o["category_id"] == "single"]
    if singles:   # E5 R8.5: where each single is, e.g. "D03-S17 ×2, B01 ×1"
        from app.services import locations
        where = await locations.where(db, singles)
        for o in out:
            if o["category_id"] == "single":
                o["locations"] = where.get(o["id"], [])
    return out


def list_query(category: str | None = None, game: str | None = None, q: str | None = None,
               low_stock: bool = False, online: bool | None = None, active: bool | None = True,
               in_stock: bool = False):
    query = select(Sku)
    if category:
        query = query.where(Sku.category_id.in_(category.split(",")))
    if game:
        query = query.where(Sku.game_id == game)
    if active is not None:
        query = query.where(Sku.active.is_(active))
    if online is not None:
        query = query.where(Sku.available_online.is_(online))
    if low_stock:
        query = query.where(Sku.tracked.is_(True), Sku.low_stock_threshold.is_not(None),
                            Sku.quantity <= Sku.low_stock_threshold)
    if in_stock:
        query = query.where(or_(Sku.tracked.is_(False), Sku.quantity > Sku.reserved_quantity))
    for word in (q or "").split():
        barcode_match = select(SkuBarcode.sku_id).where(SkuBarcode.barcode == word)
        query = query.where(or_(Sku.name.ilike(f"%{word}%"), Sku.code == word.upper(), Sku.id.in_(barcode_match)))
    return query


async def lookup(db: AsyncSession, code: str) -> Sku | None:
    code = code.strip()
    owner = await db.get(SkuBarcode, code)
    if owner is not None:
        return await db.get(Sku, owner.sku_id)
    return (await db.execute(select(Sku).where(Sku.code == code.upper()))).scalar_one_or_none()


async def _market(db: AsyncSession, card_id: str | None, product_id: str | None, finish: str | None):
    """Effective TCGplayer/Scryfall price row for a card finish or a sealed product, or None."""
    if card_id:
        card = await db.get(Card, card_id)
        game = await db.get(Game, card.game_id) if card else None
        prefer_scryfall = bool(game and game.price_source == "scryfall")
        subject, fin = ("card", card_id), finish or "normal"
    elif product_id:
        subject, fin, prefer_scryfall = ("product", product_id), "none", False
    else:
        return None
    rows = (await db.execute(select(CurrentPrice).where(
        CurrentPrice.subject_type == subject[0], CurrentPrice.subject_id == subject[1]))).scalars().all()
    return next((p for p in pick(rows, prefer_scryfall) if p.finish == fin), None)


async def price_breakdown(db: AsyncSession, *, category_id: str, game_id: str | None = None, card_id: str | None = None,
                          catalog_product_id: str | None = None, finish: str | None = None, cost_cents: int | None = None,
                          tax_category_id: str | None = None, basis: str | None = None, markup_bp: int | None = None,
                          current_shelf_price_cents: int | None = None) -> dict:
    """Suggested shelf price and every step that produced it (E1 R4.3, per-item markup).

    basis "market": market USD × exchange rate × (1 + markup), plus tax. Markup defaults to the
    most specific pricing rule (card > category > game > rarity), else 10 %.
    basis "cost": cost (pre-tax) × (1 + markup), plus tax. Markup defaults to `markup_cost_default_bp`.
    Shelf prices are tax-included; rounding and the floor apply last."""
    tax_id = tax_category_id or (await db.get(SkuCategory, category_id)).default_tax_category_id
    tax = await db.get(TaxCategory, tax_id)
    if tax is None:
        raise SkuError("unknown tax category")
    eff = await _market(db, card_id, catalog_product_id, finish)
    basis = basis or ("market" if eff is not None else "cost")
    if basis not in ("market", "cost"):
        raise SkuError("basis must be market or cost")
    rounding = await get_setting(db, "price_rounding")
    floor = int(await get_setting(db, "price_floor_cents"))
    out = {"basis": basis, "tax": {"id": tax.id, "name": tax.name, "rate_bp": tax.rate_bp},
           "rounding": rounding, "floor_cents": floor, "current_shelf_price_cents": current_shelf_price_cents,
           "market": None, "cost_cents": cost_cents}
    if eff is not None:
        out["market"] = {"usd_cents": eff.usd_cents, "basis": eff.basis, "source": eff.source, "stale": eff.stale}
    if basis == "market":
        if eff is None:
            return {**out, "available": False, "reason": "sin precio de mercado para este producto"}
        rarity = (await db.get(Card, card_id)).rarity if card_id else None
        rule = await get_applicable_rule(db, card_id or "", game_id or "", rarity, category_id)
        default_bp = rule.sell_multiplier_bp - 10000 if rule else int((DEFAULT_SELL_MULTIPLIER - 1) * 10000)
        rule_label = _rule_label(rule) if rule else "sin regla (10 %)"
        rate = Decimal(str(await get_setting(db, "usd_to_mxn")))
        base = int((Decimal(eff.usd_cents) * rate).quantize(Decimal(1), "ROUND_HALF_UP"))
        out.update(usd_to_mxn=str(rate))
    else:
        if cost_cents is None:
            return {**out, "available": False, "reason": "falta el costo"}
        default_bp, rule_label, base = int(await get_setting(db, "markup_cost_default_bp")), "margen sobre costo (configuración)", cost_cents
    used_bp = default_bp if markup_bp is None else markup_bp
    net = int((Decimal(base) * (Decimal(10000 + used_bp) / 10000)).quantize(Decimal(1), "ROUND_HALF_UP"))
    with_tax = shelf_from_net(net, tax.rate_bp)
    from app.pos.tax import round_price
    shelf = max(round_price(with_tax, rounding), floor)
    out.update(available=True, base_mxn_cents=base, markup_bp=used_bp, default_markup_bp=default_bp,
               markup_source="item" if markup_bp is not None else "config", rule=rule_label,
               net_before_rounding_cents=net, with_tax_cents=with_tax, shelf_price_cents=shelf,
               net_price_cents=split_tax(shelf, tax.rate_bp)[0])
    # kept for older callers
    out["market_mxn_cents"] = base if basis == "market" else None
    out["market_usd_cents"] = eff.usd_cents if eff is not None else None
    return out


def _rule_label(rule) -> str:
    parts = [x for x in (rule.game_id, rule.category_id, rule.rarity) if x]
    if rule.card_id:
        parts = [f"carta {rule.card_id}"]
    return f"regla {' · '.join(parts) or 'general'} (+{(rule.sell_multiplier_bp - 10000) / 100:g} %)"


async def price_suggestion(db: AsyncSession, sku: Sku, **overrides) -> dict:
    """The SKU's own basis/markup/tax unless `overrides` (basis, markup_bp, tax_category_id, cost_cents) say otherwise."""
    def pick_(k, own):
        return overrides[k] if k in overrides else own
    return await price_breakdown(
        db, category_id=sku.category_id, game_id=sku.game_id, card_id=sku.card_id, catalog_product_id=sku.catalog_product_id,
        finish=sku.finish, cost_cents=pick_("cost_cents", sku.cost_cents), tax_category_id=pick_("tax_category_id", sku.tax_category_id),
        basis=pick_("basis", sku.price_basis), markup_bp=pick_("markup_bp", sku.markup_bp),
        current_shelf_price_cents=sku.shelf_price_cents)


def sku_image(s, product_local: dict) -> str | None:
    """A staff-uploaded photo wins; a remote catalog URL copied at creation gives way to the local mirror (E7)."""
    if s.image_url and not s.image_url.startswith("http"):
        return s.image_url
    return product_local.get(s.catalog_product_id) or s.image_url


async def add_single_stock(db: AsyncSession, card_id: str, quantity: int, *, condition: str = "NM",
                           language: str = "en", finish: str = "normal", unit_cost_cents: int | None = None,
                           shelf_price_cents: int | None = None, reason: str = "receive",
                           ref_type: str | None = None, ref_id=None, marks=None) -> Sku:
    """Find or create the single SKU for (card, condition, language, finish) and
    add `quantity` to it. Used by the inventory page, scanner intake and trade-ins."""
    condition, language, finish = condition.upper(), language.lower(), finish.lower()
    marks = norm_marks(marks)
    sku = (await db.execute(select(Sku).where(Sku.card_id == card_id, Sku.condition == condition,
                                              Sku.language == language, Sku.finish == finish,
                                              Sku.marks == marks))).scalar_one_or_none()
    if sku is None:
        sku = await create_sku(db, {"source": "card", "card_id": card_id, "condition": condition, "marks": marks,
                                    "language": language, "finish": finish, "shelf_price_cents": shelf_price_cents})
    elif shelf_price_cents is not None and sku.shelf_price_cents is None:
        sku.shelf_price_cents = shelf_price_cents
    if quantity:
        await inventory.apply(db, sku.id, quantity, reason, unit_cost_cents=unit_cost_cents,
                              ref_type=ref_type, ref_id=ref_id)
    await db.refresh(sku)
    return sku


async def in_store(db: AsyncSession, *, card_ids: list[str] | None = None,
                   product_ids: list[int] | None = None) -> dict:
    """What the store has on the shelf for these cards or catalog products
    (E1 R4.2): card/product id -> stocked active SKUs with their tax-included
    shelf price and sellable units, cheapest first."""
    if not card_ids and not product_ids:
        return {}
    col = Sku.card_id if card_ids else Sku.catalog_product_id
    rows = (await db.execute(select(Sku).where(col.in_(card_ids or product_ids), Sku.active.is_(True),
                                               Sku.quantity > Sku.reserved_quantity,
                                               Sku.shelf_price_cents.is_not(None))
                             .order_by(Sku.shelf_price_cents))).scalars().all()
    out: dict = {}
    for s in rows:
        out.setdefault(s.card_id if card_ids else s.catalog_product_id, []).append({
            "sku_id": s.id, "code": s.code, "condition": s.condition, "finish": s.finish, "language": s.language,
            "shelf_price_cents": s.shelf_price_cents, "sellable": s.quantity - s.reserved_quantity})
    return out


async def singles_extra(db: AsyncSession, skus: list[Sku]) -> dict[int, dict]:
    """For the singles page: card set/number/rarity and today's market price in
    MXN cents for the SKU's finish (no pricing rule, no tax)."""
    card_ids = [s.card_id for s in skus if s.card_id]
    if not card_ids:
        return {}
    cards = {c.id: c for c in (await db.execute(select(Card).where(Card.id.in_(card_ids)))).scalars()}
    scryfall = {g for (g,) in (await db.execute(select(Game.id).where(Game.price_source == "scryfall"))).all()}
    rate = await get_setting(db, "usd_to_mxn")
    by_card: dict[str, list] = {}
    for r in (await db.execute(select(CurrentPrice).where(CurrentPrice.subject_type == "card",
                                                          CurrentPrice.subject_id.in_(card_ids)))).scalars():
        by_card.setdefault(r.subject_id, []).append(r)
    out = {}
    for s in skus:
        c = cards.get(s.card_id)
        if c is None:
            continue
        eff = next((p for p in pick(by_card.get(c.id, []), c.game_id in scryfall) if p.finish == s.finish), None)
        out[s.id] = {"set_id": c.set_id, "collector_number": c.collector_number, "rarity": c.rarity,
                     "market_mxn_cents": apply_rate(eff.usd_cents, rate) if eff else None}
    return out
