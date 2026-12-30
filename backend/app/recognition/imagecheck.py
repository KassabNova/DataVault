"""Image check (E5 task 4): does the scan look like the card the printed code points to?

The reference is that card's catalog image, downloaded once and cached in ``data/recognition/refs/``
(no full mirror). Only the artwork box is compared, so a Spanish or Japanese print of the same card
still matches. Score 0–1 = mean of the normalised correlation of the grey artwork (64×64) and the
colour-histogram intersection. OpenCV/numpy only (Docker image)."""
from __future__ import annotations

import hashlib
import urllib.request
from pathlib import Path

ART = {"mtg": (0.08, 0.11, 0.92, 0.55), "riftbound": (0.06, 0.06, 0.94, 0.50), "pokemon": (0.08, 0.10, 0.92, 0.48)}
ART_DEFAULT = (0.08, 0.08, 0.92, 0.52)


def ref_path(data_dir: Path, card_id: str) -> Path:
    return data_dir / "recognition" / "refs" / f"{hashlib.sha1(card_id.encode()).hexdigest()[:16]}.jpg"


def fetch_ref(data_dir: Path, card_id: str, url: str | None, timeout: float = 8.0) -> Path | None:
    """Cached catalog image for the card; None when there's no URL or the download fails (→ review)."""
    p = ref_path(data_dir, card_id)
    if p.exists():
        return p
    if not url:
        return None
    try:
        req = urllib.request.Request(url, headers={"User-Agent": "SectorSeven/1.0 (store inventory)"})
        with urllib.request.urlopen(req, timeout=timeout) as r:
            data = r.read(8_000_000)
    except Exception:  # noqa: BLE001 — offline or 404: the card just goes to review
        return None
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_bytes(data)
    return p


def _art(img, game_id: str):
    import numpy as np
    from PIL import Image
    img = img.convert("RGB")
    if img.width > img.height:            # some catalog images are landscape (battlefields)
        img = img.rotate(90, expand=True)
    x0, y0, x1, y1 = ART.get(game_id, ART_DEFAULT)
    w, h = img.size
    a = img.crop((int(w * x0), int(h * y0), int(w * x1), int(h * y1)))
    return np.asarray(a.resize((64, 64), Image.BILINEAR)).astype(np.float32)


def score(scan_card, ref_img, game_id: str) -> float:
    import numpy as np
    a, b = _art(scan_card, game_id), _art(ref_img, game_id)
    ga, gb = a.mean(2).ravel(), b.mean(2).ravel()
    ga, gb = (ga - ga.mean()) / (ga.std() + 1e-6), (gb - gb.mean()) / (gb.std() + 1e-6)
    ncc = float(np.clip((ga * gb).mean(), -1, 1))

    def hist(x):
        q = (x.reshape(-1, 3) // 32).astype(int)
        h = np.bincount(q[:, 0] * 64 + q[:, 1] * 8 + q[:, 2], minlength=512).astype(np.float32)
        return h / h.sum()
    inter = float(np.minimum(hist(a), hist(b)).sum())
    return round((max(ncc, 0.0) + inter) / 2, 4)
