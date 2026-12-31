"""Give every card a readable URL slug (/carta/<game>/<set>/<number>-<name>).

    python -m scripts.fill_card_slugs
    docker compose exec backend python -m scripts.fill_card_slugs"""
import asyncio

from app.catalog.slugs import fill
from app.database import async_session


async def main() -> None:
    async with async_session() as db:
        n = await fill(db)
        await db.commit()
    print(f"{n} slugs")


if __name__ == "__main__":
    asyncio.run(main())
