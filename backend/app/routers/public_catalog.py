"""Public read-only catalog for the shop and the in-store kiosk (E0 R4.2):
games list, card search, price lookup. Same handlers as the staff routes."""
from fastapi import APIRouter

from app.routers.cards import search_cards
from app.routers.prices import get_card_prices
from app.routers.system import list_games

router = APIRouter(prefix="/api/v1/public/catalog", tags=["public catalog"])
router.add_api_route("/games", list_games, methods=["GET"])
router.add_api_route("/search", search_cards, methods=["GET"])
router.add_api_route("/prices/lookup", get_card_prices, methods=["GET"])
