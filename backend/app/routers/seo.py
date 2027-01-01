"""E11 task 5 (R7): what search engines and link previews read.

The shop is built in the browser, so crawlers that don't run JavaScript (WhatsApp, Facebook, Discord) would see
an empty page. nginx serves `index.html` with server-side includes: the `<head>` asks
`GET /api/v1/public/seo/head/<page path>` for its title, description, canonical link, Open Graph tags and, on
card and product pages, a schema.org `Product` block (JSON-LD) with price in MXN, availability and condition.
`/sitemap.xml` lists the home, the main sections and every variant and product in stock online.
"""
from __future__ import annotations

import json
from html import escape


from fastapi import APIRouter, Depends, Request
from fastapi.responses import HTMLResponse, Response
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.catalog.games import enabled_game_ids
from app.catalog.slugs import card_path, split_path
from app.catalog.treatments import split_name
from app.config import settings
from app.database import get_db
from app.models.card import Card
from app.models.catalog import CatalogProduct
from app.models.game import CardSet
from app.models.sku import Sku
from app.money import from_cents
from app.services.skus import FINISHES
from app.settings_registry import get_setting

router = APIRouter(prefix="/api/v1/public/seo", tags=["seo"])

FINISH_LABEL = {"normal": "", "foil": "Foil", "etched": "Etched", "reverse": "Reverse Holo", "cold": "Cold Foil",
                "rainbow": "Rainbow Foil", "limited": "Limited", "first": "1st Edition", "first_foil": "1st Ed. Foil",
                "first_cold": "1st Ed. Cold Foil", "first_rainbow": "1st Ed. Rainbow Foil"}
SECTIONS = {"": "Inicio", "catalogo": "Catálogo", "juegos-de-mesa": "Juegos de mesa", "eventos": "Eventos y torneos",
            "ludoteca": "Ludoteca", "visitanos": "Visítanos", "taller": "Taller 3D",
            "celebra": "Celebra en Sector Seven", "vende": "Vende tus cartas", "condiciones": "Condiciones de las cartas"}
PICKUP = "http://purl.org/goodrelations/v1#DeliveryModePickUp"
SITEMAP_MAX = 45_000          # one file holds up to 50,000 URLs


def _base() -> str:
    return settings.public_base_url.rstrip("/")


def _abs(url: str | None) -> str | None:
    if not url:
        return None
    return url if url.startswith(("http://", "https://")) else f"{_base()}{url if url.startswith('/') else '/' + url}"


def _online(enabled):
    return (Sku.available_online.is_(True), Sku.active.is_(True), Sku.shelf_price_cents.is_not(None),
            (Sku.game_id.is_(None)) | Sku.game_id.in_(enabled))


def _in_stock(s: Sku) -> bool:
    return s.online_quantity > 0 and s.quantity > s.reserved_quantity


def _jsonld(data: dict) -> str:
    # "<" escaped so a name can never close the script element
    return ('<script type="application/ld+json">'
            + json.dumps(data, ensure_ascii=False, separators=(",", ":")).replace("<", "\\u003c") + "</script>")


def _head(title: str, description: str, url: str, image: str | None = None, kind: str = "website",
          extra: str = "") -> str:
    t, d, u = escape(title), escape(description[:300]), escape(url)
    tags = [f"<title>{t}</title>", f'<meta name="description" content="{d}">', f'<link rel="canonical" href="{u}">',
            f'<meta property="og:type" content="{kind}">', f'<meta property="og:title" content="{t}">',
            f'<meta property="og:description" content="{d}">', f'<meta property="og:url" content="{u}">',
            '<meta property="og:locale" content="es_MX">', '<meta property="og:site_name" content="Sector Seven">',
            f'<meta name="twitter:card" content="{"summary_large_image" if image else "summary"}">']
    if image:
        tags.append(f'<meta property="og:image" content="{escape(image)}">')
    return "\n".join(tags) + ("\n" + extra if extra else "")


async def _store(db) -> dict:
    return {k: await get_setting(db, f"store_{k}") for k in ("display_name", "tagline", "address", "phone", "instagram")}


async def _card_head(db, enabled, card_id: str, finish: str | None) -> str | None:
    card = await db.get(Card, card_id)
    if card is None or card.game_id not in enabled:
        return None
    cs = await db.get(CardSet, card.set_id)
    skus = (await db.execute(select(Sku).where(Sku.card_id == card.id, *_online(enabled)))).scalars().all()
    if finish not in FINISHES:
        stocked = sorted((s for s in skus if _in_stock(s)), key=lambda s: s.shelf_price_cents)
        finish = stocked[0].finish if stocked else "normal"
    mine = [s for s in skus if s.finish == finish]
    stock = [s for s in mine if _in_stock(s)]
    base = card.name_en if card.game_id == "mtg" else split_name(card.game_id, card.name_en)[0]
    number = card.collector_number.split("#")[0]
    variant = " / ".join(x for x in (card.treatment, FINISH_LABEL.get(finish, finish)) if x)
    set_part = f"{cs.code.upper()} {number}" if cs else number
    name = f"{base} ({set_part}){' / ' + variant if variant else ''}"
    price = min((s.shelf_price_cents for s in stock), default=None) or min((s.shelf_price_cents for s in mine), default=None)
    url = f"{_base()}{card_path(card.slug, card.id, finish)}"
    image = _abs(card.img_large)
    meta = json.loads(card.metadata_) if card.metadata_ else {}
    set_name = cs.name if cs else card.set_id
    if price is not None:
        what = f"${from_cents(price):,.2f} MXN" + (" · en existencia" if stock else " · agotado")
    else:
        what = "pregunta por ella en tienda"
    description = f"{name}, {set_name}. {what}. Aparta en línea y recoge en Sector Seven, Zapopan."
    product = {"@context": "https://schema.org", "@type": "Product", "name": name,
               "sku": f"{card.id}|{finish}", "category": "Trading cards",
               "brand": {"@type": "Brand", "name": _game_name(card.game_id)}}
    if image:
        product["image"] = [image]
    rules = meta.get("rules_text")
    if rules:
        product["description"] = rules[:500]
    if price is not None:
        product["offers"] = {"@type": "Offer", "url": url, "priceCurrency": "MXN", "price": f"{from_cents(price):.2f}",
                             "availability": "https://schema.org/InStock" if stock else "https://schema.org/OutOfStock",
                             "itemCondition": "https://schema.org/UsedCondition", "availableDeliveryMethod": PICKUP,
                             "seller": {"@type": "Organization", "name": "Sector Seven"}}
    return _head(f"{name} · Sector Seven", description, url, image, "product", _jsonld(product))


_GAMES: dict[str, str] = {}


def _game_name(game_id: str) -> str:
    return _GAMES.get(game_id) or {"mtg": "Magic: The Gathering", "pokemon": "Pokémon TCG", "riftbound": "Riftbound",
                                   "lorcana": "Disney Lorcana", "onepiece": "One Piece Card Game", "yugioh": "Yu-Gi-Oh!",
                                   "swu": "Star Wars: Unlimited", "fab": "Flesh and Blood"}.get(game_id, game_id)


async def _product_head(db, enabled, sku_id: int) -> str | None:
    from app.routers.shop import SHOP_CATEGORIES
    s = await db.get(Sku, sku_id)
    if (s is None or s.category_id not in SHOP_CATEGORIES or not s.active or not s.available_online
            or s.shelf_price_cents is None or (s.game_id and s.game_id not in enabled)):
        return None
    image = s.image_url
    if not image and s.catalog_product_id:
        cp = await db.get(CatalogProduct, s.catalog_product_id)
        image = cp.img if cp else None
    image = _abs(image)
    url = f"{_base()}/producto/{s.id}"
    stock = _in_stock(s) or s.made_to_order
    price = f"{from_cents(s.shelf_price_cents):.2f}"
    description = (s.notes or "").strip() or f"{s.name}. ${from_cents(s.shelf_price_cents):,.2f} MXN en Sector Seven, Zapopan."
    product = {"@context": "https://schema.org", "@type": "Product", "name": s.name, "sku": str(s.id),
               "description": description[:500],
               "offers": {"@type": "Offer", "url": url, "priceCurrency": "MXN", "price": price,
                          "availability": "https://schema.org/InStock" if stock else "https://schema.org/OutOfStock",
                          "itemCondition": "https://schema.org/NewCondition", "availableDeliveryMethod": PICKUP,
                          "seller": {"@type": "Organization", "name": "Sector Seven"}}}
    if image:
        product["image"] = [image]
    if s.game_id:
        product["brand"] = {"@type": "Brand", "name": _game_name(s.game_id)}
    return _head(f"{s.name} · Sector Seven", description, url, image, "product", _jsonld(product))


async def _default_head(db, path: str) -> str:
    store = await _store(db)
    name = store.get("display_name") or "Sector Seven"
    tagline = store.get("tagline") or "TCG, juegos de mesa y torneos en Zapopan, Jalisco."
    section = SECTIONS.get(path.strip("/"))
    url = f"{_base()}/{path.strip('/')}" if path.strip("/") else f"{_base()}/"
    title = f"{section} · {name}" if section and section != "Inicio" else f"{name} · TCG y juegos de mesa"
    extra = ""
    if not path.strip("/"):
        biz = {"@context": "https://schema.org", "@type": "Store", "name": name, "url": url,
               "image": f"{_base()}/brand/favicon.png", "description": tagline}
        if store.get("address"):
            biz["address"] = store["address"]
        if store.get("phone"):
            biz["telephone"] = store["phone"]
        if store.get("instagram"):
            biz["sameAs"] = [f"https://www.instagram.com/{store['instagram'].lstrip('@')}"]
        extra = _jsonld(biz)
    return _head(title, tagline, url, f"{_base()}/brand/favicon.png", extra=extra)


async def _browse_head(db, enabled, path: str) -> str | None:
    """E13 R5.3: /carta, /carta/<game>, /carta/<game>/<set> and the same under /sellado."""
    from app.models.game import Game
    root, *rest = path.split("/")
    what = "Singles" if root == "carta" else "Sellado"
    if not rest:
        return _head(f"{what} por juego · Sector Seven", f"{what} de TCG en Sector Seven, GDL: explora por juego y por set.", f"{_base()}/{root}")
    game = await db.get(Game, rest[0])
    if game is None or game.id not in enabled:
        return None
    if len(rest) == 1:
        return _head(f"{game.name} · {what} · Sector Seven", f"{what} de {game.name} en Sector Seven, GDL, por set. Aparta en línea y recoge en tienda.",
                     f"{_base()}/{root}/{game.id}")
    cs = (await db.execute(select(CardSet).where(CardSet.slug == f"{rest[0]}/{rest[1]}".lower()))).scalar_one_or_none()
    if cs is None:
        return None
    if root == "carta":
        n = (await db.execute(select(func.count(func.distinct(Sku.card_id))).join(Card, Card.id == Sku.card_id).where(
            Card.set_id == cs.id, Sku.category_id == "single", *_online(enabled), Sku.online_quantity > 0))).scalar()
        desc = f"{n} cartas de {cs.name} ({game.name}) en existencia en Sector Seven, GDL."
        url = f"{_base()}/carta/{cs.slug}?in_stock=1"
    else:
        desc = f"Producto sellado de {cs.name} ({game.name}) en Sector Seven, GDL."
        url = f"{_base()}/sellado/{cs.slug}"
    image = f"{_base()}{_icon(cs)}" if cs.icon_path else None
    return _head(f"{cs.name} · {game.name}{'' if root == 'carta' else ' · Sellado'} · Sector Seven", desc, url, image)


def _icon(cs) -> str:
    return f"/api/v1/public/catalog/set-icons/{cs.icon_path}.svg"


@router.get("/head/{path:path}", response_class=HTMLResponse, include_in_schema=False)
async def head(path: str, request: Request, db: AsyncSession = Depends(get_db)):
    """The page's head tags for nginx's server-side include. Never fails: unknown pages get the site defaults."""
    enabled = await enabled_game_ids(db)
    q = request.query_params
    html = None
    path = path.strip("/")
    try:
        if path == "carta" and q.get("id"):
            html = await _card_head(db, enabled, q["id"][:200], q.get("finish"))
        elif path.startswith("carta/") and path.count("/") >= 3:
            slug, fin = split_path(path[6:])
            cid = (await db.execute(select(Card.id).where(Card.slug == slug[:220]))).scalar()
            html = await _card_head(db, enabled, cid, fin) if cid else None
        elif path in ("carta", "sellado") or path.startswith(("carta/", "sellado/")):
            html = await _browse_head(db, enabled, path)
        elif path.startswith("producto/") and path.split("/", 1)[1].isdigit():
            html = await _product_head(db, enabled, int(path.split("/", 1)[1]))
    except Exception:  # noqa: BLE001 - a broken record must not break the page
        html = None
    if html is None:
        html = await _default_head(db, path if path in SECTIONS else "")
    if path.startswith(("tienda", "entrar", "cuenta", "mis-pedidos", "carrito", "avisos", "baja")):
        html += '\n<meta name="robots" content="noindex">'
    return HTMLResponse(html, headers={"Cache-Control": "no-store"})


@router.get("/sitemap.xml", include_in_schema=False)
async def sitemap(db: AsyncSession = Depends(get_db)):
    from app.routers.shop import SHOP_CATEGORIES
    enabled = await enabled_game_ids(db)
    base = _base()
    urls = [f"{base}/"] + [f"{base}/{p}" for p in SECTIONS if p]
    rows = (await db.execute(select(Sku.card_id, Sku.finish, Card.slug).join(Card, Card.id == Sku.card_id).where(
        Sku.category_id == "single", Sku.card_id.is_not(None), *_online(enabled), Sku.online_quantity > 0,
        Sku.quantity > Sku.reserved_quantity).distinct().limit(SITEMAP_MAX))).all()
    urls += [escape(f"{base}{card_path(slug, cid, fin)}") for cid, fin, slug in rows]
    # E13: game and set pages with stock
    set_rows = (await db.execute(select(CardSet.slug).join(Card, Card.set_id == CardSet.id).join(Sku, Sku.card_id == Card.id).where(
        Sku.category_id == "single", *_online(enabled), Sku.online_quantity > 0, CardSet.slug.is_not(None)).distinct())).scalars().all()
    games = sorted({s.split("/")[0] for s in set_rows})
    urls += [f"{base}/carta"] + [f"{base}/carta/{g}" for g in games] + [escape(f"{base}/carta/{s}?in_stock=1") for s in set_rows]
    from app.models.catalog import CatalogProduct
    sealed = (await db.execute(select(CardSet.slug).join(CatalogProduct, CatalogProduct.set_id == CardSet.id)
                               .join(Sku, Sku.catalog_product_id == CatalogProduct.id).where(
        Sku.category_id == "sealed", *_online(enabled), CardSet.slug.is_not(None)).distinct())).scalars().all()
    urls += [f"{base}/sellado"] + [f"{base}/sellado/{g}" for g in sorted({s.split('/')[0] for s in sealed})] + [f"{base}/sellado/{s}" for s in sealed]
    urls += [f"{base}/producto/{s}" for s in (await db.execute(select(Sku.slug).where(
        Sku.category_id.in_(SHOP_CATEGORIES), *_online(enabled), Sku.slug.is_not(None)))).scalars()]
    pids = (await db.execute(select(Sku.id).where(Sku.category_id.in_(SHOP_CATEGORIES), *_online(enabled))
                             .limit(SITEMAP_MAX))).scalars().all()
    urls += [f"{base}/producto/{i}" for i in pids if False]   # E13: products are listed by slug above
    body = '<?xml version="1.0" encoding="UTF-8"?>\n<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">\n' + \
        "\n".join(f"<url><loc>{u}</loc></url>" for u in urls[:50_000]) + "\n</urlset>\n"
    return Response(body, media_type="application/xml", headers={"Cache-Control": "public, max-age=3600"})
