"""Public read-only catalog for the shop and the in-store kiosk (E0 R4.2):
games list, card search, price lookup. Same handlers as the staff routes. Plus MTG set symbols (E11 R3)."""
from fastapi import APIRouter, Depends, HTTPException, Query, Request
from sqlalchemy.ext.asyncio import AsyncSession

from app.database import get_db
from fastapi.responses import FileResponse

from app.catalog.set_icons import NAME_RE, icon_dir

from app.routers.cards import card_printings, search_cards
from app.routers.prices import get_card_prices
from app.routers.system import list_games

router = APIRouter(prefix="/api/v1/public/catalog", tags=["public catalog"])
router.add_api_route("/games", list_games, methods=["GET"])
router.add_api_route("/search", search_cards, methods=["GET"])
router.add_api_route("/printings", card_printings, methods=["GET"])


async def kiosk_lookup(request: Request, card_id: str = Query(...), db: AsyncSession = Depends(get_db)):
    """The kiosk's price lookup; each one counts as a view of the card (E4 R12 signal b)."""
    result = await get_card_prices(card_id=card_id, db=db)
    from app.catalog.popularity import count_view
    await count_view(db, card_id, request.headers.get("user-agent"))
    await db.commit()
    return result


router.add_api_route("/prices/lookup", kiosk_lookup, methods=["GET"])


@router.get("/set-icons/{name}.svg", include_in_schema=False)
async def set_icon(name: str):
    """A cached set symbol. The name is checked against a strict pattern (no paths); the SVG is sent with a
    policy that blocks scripts, so it can only ever be an image."""
    if not NAME_RE.match(name):
        raise HTTPException(404)
    path = icon_dir() / f"{name}.svg"
    if not path.is_file():
        raise HTTPException(404)
    return FileResponse(path, media_type="image/svg+xml", headers={
        "Cache-Control": "public, max-age=604800",
        "Content-Security-Policy": "default-src 'none'; style-src 'unsafe-inline'; sandbox",
        "X-Content-Type-Options": "nosniff"})
