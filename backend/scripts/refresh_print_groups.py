"""E11 task 1: fill card treatment and print group from the stored catalog (no network).

    python -m scripts.refresh_print_groups [game ...]
    docker compose exec backend python -m scripts.refresh_print_groups

MTG is filled by the Scryfall sync (it needs Scryfall's oracle ids): run the `scryfall_sync` job.
Prints the cards changed per game and the coverage per game."""
import asyncio
import json
import sys

from app.catalog.treatments import coverage, refresh
from app.database import async_session


async def main(games: list[str]) -> None:
    async with async_session() as db:
        changed = await refresh(db, games or None)
        await db.commit()
        print(json.dumps({"changed": changed, "coverage": await coverage(db)}, indent=1))


if __name__ == "__main__":
    asyncio.run(main(sys.argv[1:]))
