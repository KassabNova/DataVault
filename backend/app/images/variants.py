"""E7 R6: WebP variants made from originals. Regenerable at any time; bump DEFINITION_VERSION to rebuild all."""
from __future__ import annotations

import os
from datetime import datetime
from pathlib import Path

from sqlalchemy import select, text

from app.images import paths
from app.models.image import ImageVariant

DEFINITION_VERSION = 1
VARIANTS = {"normal": (488, 680), "thumb": (146, 204)}     # fit inside; landscape images fit the swapped box
QUALITY = {"normal": 82, "thumb": 78}


def make(original: Path, sha: str) -> dict[str, tuple[int, int, int]]:
    """Write every variant of one original; returns {variant: (width, height, bytes)}. CPU only."""
    from PIL import Image, ImageOps
    out = {}
    with Image.open(original) as src:
        im = ImageOps.exif_transpose(src)
        im = im.convert("RGBA" if im.mode in ("RGBA", "LA", "P") else "RGB")
        for name, (bw, bh) in VARIANTS.items():
            if im.width > im.height:
                bw, bh = bh, bw
            v = im.copy()
            v.thumbnail((bw, bh), Image.LANCZOS)
            dest = paths.variant_path(name, sha)
            dest.parent.mkdir(parents=True, exist_ok=True)
            tmp = dest.with_suffix(".tmp")
            v.save(tmp, "WEBP", quality=QUALITY[name], method=4)
            os.replace(tmp, dest)
            out[name] = (v.width, v.height, dest.stat().st_size)
    return out


async def ensure(db, sha: str, source: str, ext: str, force: bool = False) -> bool:
    """Variants for one original, unless they're current. Caller commits."""
    import asyncio
    have = {v.variant: v for v in (await db.execute(select(ImageVariant).where(ImageVariant.sha256 == sha))).scalars()}
    if not force and all(n in have and have[n].definition_version == DEFINITION_VERSION
                         and paths.variant_path(n, sha).exists() for n in VARIANTS):
        return False
    made = await asyncio.to_thread(make, paths.original_path(source, sha, ext), sha)
    now = datetime.utcnow()
    for name, (w, h, b) in made.items():
        row = have.get(name) or ImageVariant(sha256=sha, variant=name)
        row.width, row.height, row.bytes, row.definition_version, row.generated_at = w, h, b, DEFINITION_VERSION, now
        db.add(row)
    return True


async def publish(db, asset_id: int) -> None:
    """Point the card's or product's local image columns at this asset's current version (primary front only)."""
    row = (await db.execute(text(
        "SELECT a.subject_type, a.subject_id, a.role, a.face, v.sha256 FROM image_asset a "
        "JOIN image_version v ON v.id = a.current_version_id WHERE a.id = :id"), {"id": asset_id})).first()
    if row is None:
        return
    st, sid, role, face, sha = row
    if role != "primary" or face != "front":
        return
    normal, thumb = paths.variant_url("normal", sha), paths.variant_url("thumb", sha)
    if st == "card":
        await db.execute(text("UPDATE card SET local_thumb = :t, local_normal = :n WHERE id = :id"), {"t": thumb, "n": normal, "id": sid})
    else:
        await db.execute(text("UPDATE catalog_product SET local_image = :n WHERE id = :id"), {"n": normal, "id": sid})


async def unpublish(db, subject_type: str, subject_id: str) -> None:
    if subject_type == "card":
        await db.execute(text("UPDATE card SET local_thumb = NULL, local_normal = NULL WHERE id = :id"), {"id": subject_id})
    else:
        await db.execute(text("UPDATE catalog_product SET local_image = NULL WHERE id = :id"), {"id": subject_id})


async def regenerate(db, limit: int = 500, force: bool = False) -> dict:
    """Rebuild missing or outdated variants for current versions (definition change, deleted folder). Caller commits."""
    rows = (await db.execute(text(
        "SELECT DISTINCT v.sha256, v.source, v.ext, a.id FROM image_asset a JOIN image_version v ON v.id = a.current_version_id "
        "LEFT JOIN image_variant iv ON iv.sha256 = v.sha256 AND iv.variant = 'normal' "
        "WHERE a.status = 'ok' AND a.role = 'primary' AND (:force OR iv.sha256 IS NULL OR iv.definition_version < :dv) LIMIT :n"),
        {"force": 1 if force else 0, "dv": DEFINITION_VERSION, "n": limit})).all()
    made = 0
    for sha, source, ext, aid in rows:
        if paths.original_path(source, sha, ext).exists() and await ensure(db, sha, source, ext, force=force):
            made += 1
            await publish(db, aid)
    return {"checked": len(rows), "made": made}
