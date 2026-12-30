"""Recognition of one scanner file (E5). Task 5 adds the image check and the accept/review rule;
for now a unique code match is `accept` and everything else `review`."""
from __future__ import annotations

import time
from pathlib import Path


def recognize_file(path: Path, game_id: str) -> dict:
    """Blocking (run it in a thread). Returns status, code read and OCR lines; candidates come from lookup()."""
    t = time.perf_counter()
    try:
        from PIL import Image, UnidentifiedImageError
        try:
            img = Image.open(path)
            img.load()
        except (UnidentifiedImageError, OSError) as exc:
            return {"status": "unreadable", "error": str(exc)[:200]}
        from app.config import settings
        from app.recognition import code, detect
        d = detect.detect(img, game_id, settings.data_dir / "recognition" / "backs")
        if d.status != "ok":
            return {"status": d.status, "notes": d.notes, "ms": round((time.perf_counter() - t) * 1000)}
        r = code.read_card(d.card, game_id)
        return {"status": "ok", "read": r, "ms": round((time.perf_counter() - t) * 1000)}
    except ImportError as exc:     # dev machine without the recognition libraries
        return {"status": "error", "error": f"reconocimiento no disponible: {exc}"}
