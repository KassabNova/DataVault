"""Import labeled scans into the calibration set (E5 task 1).

    docker compose run --rm -v /path/to/scans:/in:ro backend python -m scripts.import_calibration /in /in/labels.json

labels.json maps each file name to [game_id, card_id], e.g. {"scan_0001.jpg": ["riftbound", "riftbound:origins:168/298"]}.
Files are copied into data/recognition/calibration/<game>/. Re-running skips files already imported."""
import asyncio
import json
import sys
from pathlib import Path


async def main(src: str, labels_path: str) -> int:
    from app.database import async_session
    from app.recognition import calibration
    labels = json.loads(Path(labels_path).read_text())
    async with async_session() as db:
        added, problems = await calibration.import_folder(db, Path(src), labels)
        await db.commit()
        total = await calibration.counts(db)
    for p in problems:
        print("  ", p)
    print(f"importadas {added}; calibración por juego: {total} (meta {calibration.TARGET} por juego)")
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(asyncio.run(main(sys.argv[1], sys.argv[2])))
