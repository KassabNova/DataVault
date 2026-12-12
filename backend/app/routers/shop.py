"""Online shop browsing (public). Lists SKUs flagged for online sale; `id` is
the SKU id, prices are MXN amounts (shelf price, IVA included)."""
from fastapi import APIRouter, Depends, Query
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.catalog.games import enabled_game_ids
from app.database import get_db
from app.models.card import Card
from app.models.catalog import CatalogProduct
from app.models.sku import Sku
from app.money import from_cents

router = APIRouter(prefix="/api/v1/shop", tags=["shop"])


def _available(s: Sku) -> int:
    return max(0, min(s.online_quantity, s.quantity - s.reserved_quantity))


def _online(enabled):
    return (Sku.available_online.is_(True), Sku.active.is_(True), Sku.online_quantity > 0,
            Sku.quantity > Sku.reserved_quantity, Sku.shelf_price_cents.is_not(None),
            (Sku.game_id.is_(None)) | Sku.game_id.in_(enabled))


@router.get("/cards")
async def browse_cards(q: str | None = None, game: str | None = None, page: int = Query(1, ge=1),
                       per_page: int = Query(24, ge=1, le=48), db: AsyncSession = Depends(get_db)):
    enabled = await enabled_game_ids(db)
    query = select(Sku, Card).join(Card, Card.id == Sku.card_id).where(Sku.category_id == "single", *_online(enabled))
    if q:
        query = query.where(Card.name_en.ilike(f"%{q}%"))
    if game:
        query = query.where(Sku.game_id == game)
    total = (await db.execute(select(func.count()).select_from(query.subquery()))).scalar_one()
    rows = (await db.execute(query.order_by(Card.name_en).offset((page - 1) * per_page).limit(per_page))).all()
    return {"items": [{
        "id": s.id, "card_id": c.id, "name": c.name_en, "image_url": c.image_url_small, "rarity": c.rarity,
        "set_id": c.set_id, "condition": s.condition, "language": s.language, "is_foil": s.finish == "foil",
        "finish": s.finish, "price": float(from_cents(s.shelf_price_cents)), "price_cents": s.shelf_price_cents,
        "available": _available(s), "game_id": s.game_id,
    } for s, c in rows], "total": total, "page": page}


@router.get("/products")
async def browse_products(game: str | None = None, page: int = Query(1, ge=1),
                          per_page: int = Query(24, ge=1, le=48), db: AsyncSession = Depends(get_db)):
    enabled = await enabled_game_ids(db)
    query = select(Sku).where(Sku.category_id != "single", *_online(enabled))
    if game:
        query = query.where(Sku.game_id == game)
    total = (await db.execute(select(func.count()).select_from(query.subquery()))).scalar_one()
    skus = (await db.execute(query.order_by(Sku.name).offset((page - 1) * per_page).limit(per_page))).scalars().all()
    images = dict((await db.execute(select(CatalogProduct.id, CatalogProduct.image_url).where(
        CatalogProduct.id.in_([s.catalog_product_id for s in skus if s.catalog_product_id])))).all())
    return {"items": [{
        "id": s.id, "name": s.name, "game_id": s.game_id, "product_type": s.category_id,
        "image_url": s.image_url or images.get(s.catalog_product_id),
        "price": float(from_cents(s.shelf_price_cents)), "price_cents": s.shelf_price_cents,
        "available": _available(s), "description": s.notes,
    } for s in skus], "total": total, "page": page}
