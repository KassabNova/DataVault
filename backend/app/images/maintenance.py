"""E7 R4.5, R5.2, R10, R4.2: re-checks, verification, manifests and placeholder detection."""
from __future__ import annotations

import hashlib
from datetime import datetime

from sqlalchemy import func, select, text

from app.images import paths, variants
from app.models.image import ImageAsset, ImagePlaceholder, ImageVersion

RECHECK_SLICES = 13
PLACEHOLDER_MIN_ASSETS = 50


def recheck_slice(now: datetime) -> int:
    return now.isocalendar()[1] % RECHECK_SLICES


async def recheck_ids(db, now: datetime | None = None) -> list[int]:
    """This week's slice of current assets (every asset about once a quarter)."""
    now = now or datetime.utcnow()
    return [i for (i,) in (await db.execute(select(ImageAsset.id).where(
        ImageAsset.status.in_(("ok", "source_gone")), ImageAsset.current_version_id.is_not(None),
        ImageAsset.id % RECHECK_SLICES == recheck_slice(now)).order_by(ImageAsset.id))).all()]


async def write_manifest(db, now: datetime | None = None) -> dict:
    """manifests/originals-<UTC date>.tsv: path, sha256, bytes of every original (from the database)."""
    now = now or datetime.utcnow()
    d = paths.root() / "manifests"
    d.mkdir(parents=True, exist_ok=True)
    out = d / f"originals-{now.date().isoformat()}.tsv"
    tmp = out.with_suffix(".tmp")
    n = total = 0
    with open(tmp, "w") as f:
        f.write("path\tsha256\tbytes\n")
        for source, sha, ext, b in (await db.execute(select(ImageVersion.source, ImageVersion.sha256, ImageVersion.ext,
                                                            func.max(ImageVersion.bytes))
                                                     .group_by(ImageVersion.source, ImageVersion.sha256, ImageVersion.ext)
                                                     .order_by(ImageVersion.source, ImageVersion.sha256))).all():
            f.write(f"{paths.original_path(source, sha, ext).relative_to(paths.root())}\t{sha}\t{b}\n")
            n += 1
            total += b
    tmp.replace(out)
    return {"file": out.name, "originals": n, "bytes": total}


def _sha(path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


async def verify(db, after_id: int = 0, limit: int = 5000) -> dict:
    """Re-hash originals of versions with id > after_id; report missing and changed files."""
    import asyncio
    rows = (await db.execute(select(ImageVersion.id, ImageVersion.source, ImageVersion.sha256, ImageVersion.ext)
                             .where(ImageVersion.id > after_id).order_by(ImageVersion.id).limit(limit))).all()
    missing, changed, seen = [], [], set()
    for vid, source, sha, ext in rows:
        if (source, sha) in seen:
            continue
        seen.add((source, sha))
        p = paths.original_path(source, sha, ext)
        if not p.exists():
            missing.append(str(p.relative_to(paths.root())))
        elif await asyncio.to_thread(_sha, p) != sha:
            changed.append(str(p.relative_to(paths.root())))
    return {"checked": len(seen), "missing": missing, "changed": changed, "last_id": rows[-1][0] if rows else after_id,
            "done": len(rows) < limit}


async def placeholder_candidates(db) -> list[dict]:
    """A sha256 shared by more than 50 assets of one source is most likely an «image not available» picture."""
    known = {(p.source, p.sha256) for p in (await db.execute(select(ImagePlaceholder))).scalars()}
    rows = (await db.execute(select(ImageVersion.source, ImageVersion.sha256, ImageVersion.ext,
                                    func.count(func.distinct(ImageVersion.asset_id)).label("n"))
                             .group_by(ImageVersion.source, ImageVersion.sha256, ImageVersion.ext)
                             .having(func.count(func.distinct(ImageVersion.asset_id)) > PLACEHOLDER_MIN_ASSETS)
                             .order_by(text("n DESC")))).all()
    return [{"source": s, "sha256": sha, "assets": n, "url": paths.variant_url("thumb", sha)}
            for s, sha, ext, n in rows if (s, sha) not in known]


async def confirm_placeholder(db, source: str, sha: str, note: str | None = None) -> int:
    """Add to the deny list; assets showing it go back to `failed` (and their local image is withdrawn)."""
    if await db.get(ImagePlaceholder, (source, sha)) is None:
        db.add(ImagePlaceholder(source=source, sha256=sha, note=note))
    rows = (await db.execute(select(ImageAsset).join(ImageVersion, ImageVersion.id == ImageAsset.current_version_id)
                             .where(ImageAsset.source == source, ImageVersion.sha256 == sha))).scalars().all()
    for a in rows:
        a.status, a.current_version_id, a.last_error, a.next_attempt_at = "failed", None, "imagen de «no disponible» de la fuente", None
        if a.role == "primary" and a.face == "front":
            await variants.unpublish(db, a.subject_type, a.subject_id)
    await db.flush()
    return len(rows)
