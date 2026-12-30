"""Evaluate the printed-code reader (E5 task 3) on labeled scans.

    docker compose run --rm -v "$PWD/backend/data/scans/processed":/scans:ro backend \
        python -m scripts.eval_code_reader /scans tests/fixtures/scans/labels.json

Per game: code read rate (a number was parsed), correct-card rate (the right card is among the lookup
results), unique rate (it is the only result), and time per card. Needs the Docker image (RapidOCR).
``python -m scripts.eval_code_reader - db`` evaluates the calibration set stored in the database."""
import asyncio
import json
import statistics
import sys
import time
from pathlib import Path


async def main(folder: str, labels_path: str) -> int:
    from app.database import async_session
    from app.recognition import code
    from app.recognition.service import recognize_file
    per: dict[str, dict] = {}
    async with async_session() as db:
        if labels_path == "db":          # the calibration set in the database (E5 task 1)
            from app.recognition import calibration
            base, labels = await calibration.labels_for_eval(db)
            folder = str(base)
        else:
            labels = {k: v for k, v in json.loads(Path(labels_path).read_text()).items() if not k.startswith("_")}
        for name, (game, want) in sorted(labels.items()):
            f = Path(folder) / name
            if not f.exists():
                print(f"  missing {name}")
                continue
            t = time.perf_counter()
            res = recognize_file(f, game)          # detect (crop/checks) → code reader, as the intake runs it
            r = res.get("read") or code.CodeRead(game)
            ids = await code.lookup(db, r) if res["status"] == "ok" else []
            ms = (time.perf_counter() - t) * 1000
            g = per.setdefault(game, {"n": 0, "read": 0, "correct": 0, "unique": 0, "ms": []})
            g["n"] += 1; g["read"] += r.found; g["correct"] += want in ids; g["unique"] += ids == [want]; g["ms"].append(ms)
            mark = "OK " if ids == [want] else "AMB" if want in ids else "XX "
            print(f"  {mark} {name:28s} {r.set_code or '-':4s} {r.number or '-':5s} {r.total or '':4s} {r.language or '':3s} → {ids[:3]} {ms:.0f} ms")
    for game, g in per.items():
        print(f"{game}: {g['n']} scans · read {g['read']}/{g['n']} · correct {g['correct']}/{g['n']} · unique {g['unique']}/{g['n']}"
              f" · median {statistics.median(g['ms']):.0f} ms, max {max(g['ms']):.0f} ms")
    return 0 if all(g["unique"] == g["n"] for g in per.values()) else 1


if __name__ == "__main__":
    sys.exit(asyncio.run(main(sys.argv[1], sys.argv[2])))
