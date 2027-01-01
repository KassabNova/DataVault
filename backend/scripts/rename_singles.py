"""Rewrite single SKU names with their printing (set, number, treatment). Idempotent.
    python -m scripts.rename_singles"""
import asyncio

from app.database import async_session
from app.services.skus import rename_singles


async def main():
    async with async_session() as db:
        n = await rename_singles(db)
        await db.commit()
    print(f"{n} SKUs renamed")


if __name__ == "__main__":
    asyncio.run(main())
