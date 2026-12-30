"""Recognition of one scanner file (E5 tasks 4–5): detect → read the code → look up → image check → decide."""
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
        return {"status": "ok", "read": r, "card": d.card, "ms": round((time.perf_counter() - t) * 1000)}
    except ImportError as exc:     # dev machine without the recognition libraries
        return {"status": "error", "error": f"reconocimiento no disponible: {exc}"}


def image_scores(card, game_id: str, refs: list[tuple[str, str | None]]) -> dict[str, float | None]:
    """Blocking. card_id → score against its catalog image; None when the image can't be had."""
    from PIL import Image
    from app.config import settings
    from app.recognition import imagecheck
    out = {}
    for cid, url in refs[:5]:
        p = imagecheck.fetch_ref(settings.data_dir, cid, url)
        try:
            out[cid] = imagecheck.score(card, Image.open(p), game_id) if p else None
        except Exception:  # noqa: BLE001 — a broken cached file counts as missing
            out[cid] = None
    return out


def decide(read_found: bool, ids: list[str], scores: dict[str, float | None], t_min: float, t_margin: float) -> tuple[str, str | None, list[str]]:
    """(decision, chosen card, reasons). Accept only a code match whose image agrees, clearly ahead of other printings."""
    if not read_found:
        return "review", None, ["no_code"]
    if not ids:
        return "review", None, ["code_not_found"]
    known = sorted(((s, c) for c, s in scores.items() if s is not None), reverse=True)
    if not known:
        return "review", ids[0] if len(ids) == 1 else None, ["image_unavailable"]
    best_s, best = known[0]
    if best_s < t_min:
        return "review", best if len(ids) == 1 else None, ["image_mismatch"]
    if len(known) > 1 and best_s - known[1][0] < t_margin:
        return "review", best, ["ambiguous_printing"]
    return "accept", best, []
