"""Seed the database with initial game entries."""
import asyncio

from sqlalchemy import select

from app.database import async_session, engine, Base
from app.models.game import Game

_TCG = {"catalog_source": "adapter", "price_source": "tcgcsv"}
GAMES = [
    {"id": "mtg", "name": "Magic: The Gathering", "tcgcsv_category_id": 1, "catalog_source": "scryfall", "price_source": "scryfall"},
    {"id": "pokemon", "name": "Pokémon TCG", "tcgcsv_category_id": 3, **_TCG},
    {"id": "lorcana", "name": "Disney Lorcana", "tcgcsv_category_id": 71, **_TCG},
    {"id": "fab", "name": "Flesh and Blood", "tcgcsv_category_id": 62, **_TCG},
    {"id": "riftbound", "name": "Riftbound", "tcgcsv_category_id": 89, "catalog_source": "tcgcsv", "price_source": "tcgcsv"},
    {"id": "yugioh", "name": "Yu-Gi-Oh!", "tcgcsv_category_id": 2, **_TCG},
    {"id": "swu", "name": "Star Wars Unlimited", "tcgcsv_category_id": 79, **_TCG},
    {"id": "onepiece", "name": "One Piece TCG", "tcgcsv_category_id": 68, **_TCG},
]


async def seed():
    async with async_session() as session:
        existing = (await session.execute(select(Game))).scalars().all()
        if existing:
            print(f"Already seeded ({len(existing)} games). Skipping.")
            return
        for g in GAMES:
            session.add(Game(**g))
        await session.commit()
        print(f"Seeded {len(GAMES)} games.")


if __name__ == "__main__":
    asyncio.run(seed())
