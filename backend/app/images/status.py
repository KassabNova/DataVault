"""E7 R2.3, R8, R9.3: progress, ETA, disk use and failures of the mirror."""
from __future__ import annotations

import shutil
from datetime import datetime

from sqlalchemy import func, select, text

from app.images import fetcher, maintenance, paths
from app.images.sources import SOURCES
from app.models.image import ImageAsset, ImageHost, ImageVariant, ImageVersion
from app.settings_registry import get_setting

STATUSES = ("pending", "ok", "failed", "source_gone", "disabled")
DEFAULT_AVG = {"scryfall": 125_000, "tcgplayer": 65_000}     # on disk (Scryfall kept as WebP 90, D14)
DEFAULT_DL = {"scryfall": 930_000, "tcgplayer": 65_000}      # downloaded


def eta_seconds(remaining: int, avg_bytes: int, rate_per_s: float, bandwidth_bps: int) -> float:
    """Remaining assets × avg size over the effective rate: the request rate, unless bandwidth is the limit."""
    if remaining <= 0:
        return 0.0
    per_s = min(rate_per_s * avg_bytes, bandwidth_bps) / max(avg_bytes, 1)
    return remaining / max(per_s, 1e-9)


async def summary(db, now: datetime | None = None) -> dict:
    now = now or datetime.utcnow()
    counts: dict[str, dict] = {}
    by_game: dict[str, dict] = {}
    for source, game, status, n in (await db.execute(select(ImageAsset.source, ImageAsset.game_id, ImageAsset.status, func.count())
                                                     .group_by(ImageAsset.source, ImageAsset.game_id, ImageAsset.status))).all():
        counts.setdefault(source, {s: 0 for s in STATUSES})[status] = counts.get(source, {}).get(status, 0) + n
        g = by_game.setdefault(game or "-", {s: 0 for s in STATUSES})
        g[status] += n
    sizes, dl = {}, {}
    for s, b, n, d in (await db.execute(text(
            "SELECT source, SUM(bytes), COUNT(*), SUM(COALESCE(source_bytes, bytes)) FROM "
            "(SELECT DISTINCT source, sha256, bytes, source_bytes FROM image_version) GROUP BY source"))).all():
        sizes[s], dl[s] = (int(b or 0), int(n or 0)), int(d or 0)
    variants_bytes = int((await db.execute(select(func.coalesce(func.sum(ImageVariant.bytes), 0)))).scalar())
    bandwidth = int(await get_setting(db, "image_mirror_bandwidth_kbps")) * 1000
    hosts = {h.host: h for h in (await db.execute(select(ImageHost))).scalars()}
    sources, etas = [], []
    for name, src in SOURCES.items():
        c = counts.get(name, {s: 0 for s in STATUSES})
        b, n = sizes.get(name, (0, 0))
        avg = b // n if n else DEFAULT_AVG.get(name, 200_000)              # on disk (WebP for D14 sources)
        avg_dl = dl.get(name, 0) // n if n else DEFAULT_DL.get(name, avg)                         # on the wire, for the time estimate
        rate = float(await get_setting(db, src.rate_setting))
        remaining = c["pending"] + c["failed"]
        eta = eta_seconds(remaining, avg_dl, rate, bandwidth)
        etas.append(eta)
        h = hosts.get(src.host)
        paused = h.paused_until if h and h.paused_until and h.paused_until > now else None
        total = sum(v for k, v in c.items() if k != "disabled")
        sources.append({"source": name, "host": src.host, **c, "total": total, "done_pct": round(100 * c["ok"] / total, 1) if total else 0,
                        "originals_bytes": b, "avg_bytes": avg, "remaining_bytes": remaining * avg, "eta_seconds": round(eta),
                        "paused_until": paused.isoformat() if paused else None, "pause_reason": h.pause_reason if paused else None})
    root = paths.root()
    try:
        free = shutil.disk_usage(root if root.exists() else root.parent).free
    except OSError:
        free = None
    min_free = int(await get_setting(db, "image_mirror_min_free_gb")) * 10**9
    return {"enabled": bool(await get_setting(db, "image_mirror_enabled")), "paused": await fetcher._paused(db),
            "sources": sources, "games": [{"game_id": g, **v} for g, v in sorted(by_game.items())],
            "eta_seconds": round(max(etas, default=0)),
            "disk": {"originals_bytes": sum(b for b, _ in sizes.values()), "variants_bytes": variants_bytes,
                     "free_bytes": free, "min_free_bytes": min_free, "low": free is not None and free < min_free},
            "placeholder_candidates": await maintenance.placeholder_candidates(db),
            "recent_errors": await failures(db, None, ("failed",), 10)}


async def failures(db, source: str | None, statuses=("failed", "source_gone"), limit: int = 200) -> list[dict]:
    q = select(ImageAsset).where(ImageAsset.status.in_(statuses))
    if source:
        q = q.where(ImageAsset.source == source)
    rows = (await db.execute(q.order_by(ImageAsset.next_attempt_at.desc().nullslast(), ImageAsset.id.desc()).limit(limit))).scalars().all()
    return [{"id": a.id, "subject_type": a.subject_type, "subject_id": a.subject_id, "face": a.face, "source": a.source,
             "status": a.status, "url": a.source_url, "http_status": a.last_http_status, "error": a.last_error,
             "attempts": a.attempts, "next_attempt_at": a.next_attempt_at.isoformat() if a.next_attempt_at else None} for a in rows]


async def retry_failed(db, source: str | None = None) -> int:
    sql = "UPDATE image_asset SET status = 'pending', attempts = 0, next_attempt_at = NULL WHERE status = 'failed'"
    res = await db.execute(text(sql + (" AND source = :s" if source else "")), {"s": source} if source else {})
    return res.rowcount or 0


async def alert(db) -> dict | None:
    """For the Dashboard: failures, gone sources, low disk, paused hosts. None when there's nothing to say."""
    c = dict((await db.execute(select(ImageAsset.status, func.count()).where(ImageAsset.status.in_(("failed", "source_gone")))
                                .group_by(ImageAsset.status))).all())
    now = datetime.utcnow()
    paused = [h.host for h in (await db.execute(select(ImageHost).where(ImageHost.paused_until > now))).scalars()]
    low = False
    if await get_setting(db, "image_mirror_enabled"):
        root = paths.root()
        try:
            low = shutil.disk_usage(root if root.exists() else root.parent).free < int(await get_setting(db, "image_mirror_min_free_gb")) * 10**9
        except OSError:
            pass
    out = {"failed": c.get("failed", 0), "source_gone": c.get("source_gone", 0), "disk_low": low, "hosts_paused": paused}
    return out if (out["failed"] or out["source_gone"] or low or paused) else None
