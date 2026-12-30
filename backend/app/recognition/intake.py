"""Scanner folder watcher (E5 task 9, R6).

PaperStream on the counter PC saves into the server's shared folder, mounted as ``data/scans/incoming``.
Every second the watcher picks up files whose size has stopped changing, moves each into the open batch
(``data/scans/batches/<id>/<seq>.<ext>``, in arrival order) or, with no open batch, into
``data/scans/unassigned/``, then recognizes pending items one by one. All state is in the database:
after a restart, files still in the folder and items still ``pending`` are picked up again."""
from __future__ import annotations

import asyncio
import json
import logging
import shutil
from datetime import datetime
from pathlib import Path

from sqlalchemy import func, select

from app.config import settings
from app.models.scan_batch import ScanBatch, ScanItem

log = logging.getLogger(__name__)
EXTS = {".jpg", ".jpeg", ".png", ".tif", ".tiff"}
_sizes: dict[str, int] = {}


def incoming() -> Path:
    return settings.data_dir / "scans" / "incoming"


def batch_dir(batch_id: int) -> Path:
    return settings.data_dir / "scans" / "batches" / str(batch_id)


def unassigned() -> Path:
    return settings.data_dir / "scans" / "unassigned"


def _ready(stable: bool) -> list[Path]:
    """Files whose size didn't change since the previous poll (PaperStream writes them in pieces)."""
    folder = incoming()
    if not folder.exists():
        return []
    out = []
    for f in sorted(folder.iterdir(), key=lambda p: (p.stat().st_mtime, p.name)):
        if not f.is_file() or f.name.startswith("."):
            continue
        size = f.stat().st_size
        if not stable or (size > 0 and _sizes.get(f.name) == size):
            out.append(f)
            _sizes.pop(f.name, None)
        else:
            _sizes[f.name] = size
    return out


async def collect(session_factory, stable: bool = True) -> int:
    """Move ready files into the open batch (or unassigned). Returns files moved into a batch."""
    files = _ready(stable)
    if not files:
        return 0
    n = 0
    async with session_factory() as db:
        batch = (await db.execute(select(ScanBatch).where(ScanBatch.status == "open").order_by(ScanBatch.id.desc()))).scalars().first()
        seq = (await db.execute(select(func.max(ScanItem.seq)).where(ScanItem.batch_id == batch.id))).scalar() or 0 if batch else 0
        for f in files:
            if batch is None:
                unassigned().mkdir(parents=True, exist_ok=True)
                shutil.move(str(f), unassigned() / f"{datetime.utcnow():%Y%m%d-%H%M%S}-{f.name}")
                continue
            seq += 1
            ext = f.suffix.lower() if f.suffix.lower() in EXTS else (f.suffix.lower() or ".bin")
            dest = batch_dir(batch.id) / f"{seq:04d}{ext}"
            dest.parent.mkdir(parents=True, exist_ok=True)
            shutil.move(str(f), dest)
            db.add(ScanItem(batch_id=batch.id, seq=seq, original_name=f.name, file_path=str(dest.relative_to(settings.data_dir)),
                            status="pending" if ext in EXTS else "unreadable", error=None if ext in EXTS else "tipo de archivo no soportado"))
            n += 1
        await db.commit()
    return n


async def recognize_pending(session_factory, recognizer=None, limit: int = 20) -> int:
    from app.recognition import code
    from app.recognition.service import recognize_file
    recognizer = recognizer or recognize_file
    done = 0
    async with session_factory() as db:
        items = (await db.execute(select(ScanItem, ScanBatch).join(ScanBatch, ScanBatch.id == ScanItem.batch_id)
                                  .where(ScanItem.status == "pending", ScanBatch.status == "open")
                                  .order_by(ScanItem.batch_id, ScanItem.seq).limit(limit))).all()
        for item, batch in items:
            res = await asyncio.to_thread(recognizer, settings.data_dir / item.file_path, batch.game_id)
            item.status, item.timings_ms, item.recognized_at = res["status"], res.get("ms"), datetime.utcnow()
            item.error = res.get("error") or (", ".join(res["notes"]) if res.get("notes") else None)
            read = res.get("read")
            if read is not None:
                item.set_code, item.number, item.ocr_text = read.set_code, read.number, json.dumps(read.raw, ensure_ascii=False)
                if batch.game_id == "mtg" and read.language and item.language is None and read.language != batch.language:
                    item.language = read.language      # MTG prints its language; the pile default covers the rest
                ids = await code.lookup(db, read)
                item.candidates = json.dumps(ids)
                item.card_id = ids[0] if len(ids) == 1 else None
                item.decision = "accept" if len(ids) == 1 else "review"
            elif item.status == "ok":
                item.decision = "review"
            await db.commit()
            done += 1
    return done


async def watcher_loop(session_factory, every: float = 1.0) -> None:
    while True:
        try:
            await collect(session_factory)
            await recognize_pending(session_factory)
        except asyncio.CancelledError:
            raise
        except Exception:  # noqa: BLE001 — one bad file must not stop the watcher
            log.exception("scan watcher")
        await asyncio.sleep(every)
