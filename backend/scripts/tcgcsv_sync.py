"""Run a TCGCSV sync by hand (E4 Part A; becomes a scheduled job in task 6).

    python -m scripts.tcgcsv_sync --game riftbound
    python -m scripts.tcgcsv_sync --game riftbound --force          # ignore last-updated
    python -m scripts.tcgcsv_sync --game riftbound --from-dir tests/fixtures/tcgcsv   # offline

Requests are spread over --window seconds (default 60) and never faster than
one every 100 ms.
"""
import argparse
import asyncio
import json
import sys
from pathlib import Path

from app.catalog.riftbound_fixes import remap_old_inventory_ids
from app.catalog.tcgcsv_apply import TcgcsvApplier
from app.config import settings
from app.database import async_session
from app.tcgcsv.client import LocalDirTransport, TcgcsvClient
from app.tcgcsv.files import FileStore
from app.tcgcsv.sync import sync_game


async def run(game: str, force: bool, window: float, from_dir: str | None, data_dir: Path) -> int:
    transport = LocalDirTransport(Path(from_dir)) if from_dir else None
    store = FileStore(data_dir / "tcgcsv")
    async with TcgcsvClient(interval=0.1 if from_dir else 1.0, transport=transport) as client:
        result = await sync_game(async_session, game, client, store, TcgcsvApplier(),
                                 window_seconds=0 if from_dir else window, force=force)
    if game == "riftbound" and result.status in ("succeeded", "partial"):
        async with async_session() as db:
            remapped, unmatched = await remap_old_inventory_ids(db)
            await db.commit()
        result.stats["inventory_remapped"] = len(remapped)
        result.stats["inventory_unmatched"] = len(unmatched)
        for old, new in remapped:
            print(f"remapped inventory {old} -> {new}")
        for old in unmatched:
            print(f"could not remap inventory {old}")
    print(json.dumps({
        "game": result.game_id, "status": result.status, "last_updated": result.last_updated,
        "groups": result.groups, "files_ok": result.files_ok, "requests": result.requests,
        "archived": result.archived, "stats": result.stats,
        "failures": [f.__dict__ for f in result.failures],
    }, indent=2))
    return 0 if result.status in ("succeeded", "skipped") else 1


def main() -> int:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--game", required=True)
    p.add_argument("--force", action="store_true")
    p.add_argument("--window", type=float, default=60.0, help="seconds to spread requests over")
    p.add_argument("--from-dir", help="serve files from a local snapshot instead of tcgcsv.com")
    p.add_argument("--data-dir", type=Path, default=settings.data_dir)
    a = p.parse_args()
    return asyncio.run(run(a.game, a.force, a.window, a.from_dir, a.data_dir))


if __name__ == "__main__":
    sys.exit(main())
