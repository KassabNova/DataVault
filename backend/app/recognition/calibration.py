"""Calibration set (E5 task 1, R5): labeled scans to measure and tune recognition."""
from __future__ import annotations

import json
import shutil
from pathlib import Path

from sqlalchemy import func, select

from app.config import settings
from app.models.scan_batch import CalibrationSample, ScanBatch, ScanItem

TARGET = 200   # per game, before the thresholds are trusted (SCANNING-WORKFLOW.md)


def folder(game_id: str) -> Path:
    return settings.data_dir / "recognition" / "calibration" / game_id


async def add_from_item(db, item: ScanItem, batch: ScanBatch, source: str) -> CalibrationSample | None:
    """Copy a reviewed scan out of its batch folder (which is deleted after 30 days) with its card. Once per item."""
    if not item.card_id or item.removed or item.status != "ok":
        return None
    old = (await db.execute(select(CalibrationSample).where(CalibrationSample.scan_item_id == item.id))).scalar_one_or_none()
    if old is not None:
        old.card_id = item.card_id      # staff changed their mind
        return old
    src = settings.data_dir / item.file_path
    if not src.exists():
        return None
    dest = folder(batch.game_id) / f"{batch.id}-{item.seq:04d}{src.suffix}"
    dest.parent.mkdir(parents=True, exist_ok=True)
    shutil.copy2(src, dest)
    s = CalibrationSample(game_id=batch.game_id, card_id=item.card_id, image_path=str(dest.relative_to(settings.data_dir)),
                          source=source, scan_item_id=item.id)
    db.add(s)
    await db.flush()
    return s


async def import_folder(db, src: Path, labels: dict[str, list[str]]) -> tuple[int, list[str]]:
    """labels: file name → [game_id, card_id] (the format of tests/fixtures/scans/labels.json)."""
    from app.models.card import Card
    added, problems = 0, []
    for name, pair in labels.items():
        if name.startswith("_") or not isinstance(pair, list) or len(pair) != 2:
            continue
        game, card_id = pair
        f = src / name
        if not f.exists():
            problems.append(f"{name}: no existe")
            continue
        if await db.get(Card, card_id) is None:
            problems.append(f"{name}: carta {card_id} no está en el catálogo")
            continue
        dest = folder(game) / f"import-{f.name}"
        if (await db.execute(select(CalibrationSample.id).where(CalibrationSample.image_path == str(dest.relative_to(settings.data_dir))))).first():
            continue
        dest.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(f, dest)
        db.add(CalibrationSample(game_id=game, card_id=card_id, image_path=str(dest.relative_to(settings.data_dir)), source="import"))
        added += 1
    await db.flush()
    return added, problems


async def counts(db) -> dict[str, int]:
    return dict((await db.execute(select(CalibrationSample.game_id, func.count()).group_by(CalibrationSample.game_id))).all())


async def labels_for_eval(db) -> tuple[Path, dict]:
    """(folder, labels) for scripts.eval_code_reader: paths relative to data_dir."""
    rows = (await db.execute(select(CalibrationSample))).scalars().all()
    return settings.data_dir, {r.image_path: [r.game_id, r.card_id] for r in rows}


def write_labels(path: Path, labels: dict) -> None:
    path.write_text(json.dumps(labels, indent=1, ensure_ascii=False))
