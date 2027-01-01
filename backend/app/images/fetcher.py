"""E7 R2.3–R2.4, R3, R4, R5.3, R9.2: download due assets politely and keep them.

Each call takes chunks of due assets (pending, or failed with next_attempt_at reached) in priority order, downloads
them with per-host rate and concurrency limits and one global bandwidth bucket, streams to tmp while hashing,
validates, keeps the file under its sha256 (never overwriting), records a version and makes the variants.
- 429/503: that host is paused (Retry-After or exponential backoff); other hosts carry on; no attempt counted.
- 404/410: `source_gone`; existing versions keep being served.
- other errors: retry with backoff, at most MAX_ATTEMPTS times.
- 20 failures in a row on a host: paused 1 h (circuit breaker), shown as an alert.
- stops when free disk is below the setting, outside active hours, when paused, or at the time budget.
State lives in the database, so a restart resumes where it stopped; a crash leaves at most a tmp file.
"""
from __future__ import annotations

import asyncio
import hashlib
import shutil
import uuid
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from email.utils import parsedate_to_datetime

import httpx
from sqlalchemy import select

from app.images import paths, store, variants
from app.images.sources import SOURCES
from app.images.throttle import ByteBucket, HostThrottle
from app.models.image import ImageAsset, ImageHost, ImagePlaceholder, ImageVersion
from app.settings_registry import get_setting

CHUNK = 500
MAX_ATTEMPTS = 8
CIRCUIT_FAILURES = 20
CIRCUIT_PAUSE = timedelta(hours=1)
STREAM_CHUNK = 64 * 1024


@dataclass
class Result:
    asset_id: int
    kind: str                     # ok | not_modified | gone | throttled | error
    status: int | None = None
    error: str | None = None
    retry_after: float | None = None
    sha: str | None = None
    tmp: object = None
    nbytes: int = 0
    stored: object = None         # store.Archived when the kept copy is a WebP re-encode (D14)
    checked: object = None
    etag: str | None = None
    last_modified: str | None = None


@dataclass
class Gate:
    ok: bool
    reason: str | None = None
    free_gb: float | None = None


@dataclass
class Stats:
    downloaded: int = 0
    bytes: int = 0
    not_modified: int = 0
    gone: int = 0
    failed: int = 0
    throttled: int = 0
    chunks: int = 0
    stopped: str | None = None
    hosts_paused: list = field(default_factory=list)


def in_active_hours(spec: str, hour: int) -> bool:
    """'22-8' = from 22:00 to 08:00; empty = always."""
    spec = (spec or "").strip()
    if not spec:
        return True
    try:
        a, b = (int(x) % 24 for x in spec.split("-", 1))
    except ValueError:
        return True
    return a <= hour < b if a < b else (hour >= a or hour < b) if a != b else True


def retry_after_seconds(value: str | None, now: datetime) -> float | None:
    if not value:
        return None
    try:
        return max(0.0, float(value))
    except ValueError:
        pass
    try:
        return max(0.0, (parsedate_to_datetime(value).replace(tzinfo=None) - now).total_seconds())
    except (TypeError, ValueError):
        return None


async def gate(db, now: datetime, ignore_enabled: bool = False) -> Gate:
    if not ignore_enabled and not await get_setting(db, "image_mirror_enabled"):
        return Gate(False, "disabled")
    if await _paused(db):
        return Gate(False, "paused")
    from datetime import timezone

    from app.store_time import store_tz
    local_hour = now.replace(tzinfo=timezone.utc).astimezone(store_tz()).hour
    if not in_active_hours(await get_setting(db, "image_mirror_active_hours"), local_hour):
        return Gate(False, "outside_hours")
    root = paths.root()
    root.mkdir(parents=True, exist_ok=True)
    free_gb = shutil.disk_usage(root).free / 1e9
    if free_gb < int(await get_setting(db, "image_mirror_min_free_gb")):
        return Gate(False, "disk_low", free_gb)
    return Gate(True, None, free_gb)


async def _paused(db) -> bool:
    return bool(await get_setting(db, "image_mirror_paused"))


async def set_paused(db, paused: bool, actor: str = "staff") -> None:
    from app.settings_registry import set_setting
    await set_setting(db, "image_mirror_paused", paused, actor=actor)


async def _hosts(db, now: datetime) -> dict[str, ImageHost]:
    rows = {h.host: h for h in (await db.execute(select(ImageHost))).scalars()}
    for s in SOURCES.values():
        if s.host not in rows:
            rows[s.host] = ImageHost(host=s.host, consecutive_failures=0, backoff_level=0)
            db.add(rows[s.host])
    return rows


def _headers(contact: str, asset: ImageAsset, conditional: bool) -> dict:
    h = {"User-Agent": f"tcg-store-mirror/1.0 (+contact: {contact})", "Accept": "image/avif,image/webp,image/png,image/jpeg,image/*;q=0.8"}
    if conditional:
        if asset.etag:
            h["If-None-Match"] = asset.etag
        if asset.last_modified:
            h["If-Modified-Since"] = asset.last_modified
    return h


async def _download(client: httpx.AsyncClient, asset: ImageAsset, headers: dict, bucket: ByteBucket, now: datetime) -> Result:
    tmp_dir = paths.tmp_dir()
    tmp_dir.mkdir(parents=True, exist_ok=True)
    tmp = tmp_dir / f"{uuid.uuid4().hex}.part"
    try:
        async with client.stream("GET", asset.source_url, headers=headers) as r:
            if r.status_code == 304:
                return Result(asset.id, "not_modified", 304)
            if r.status_code in (404, 410):
                return Result(asset.id, "gone", r.status_code)
            if r.status_code in (429, 503):
                return Result(asset.id, "throttled", r.status_code,
                              retry_after=retry_after_seconds(r.headers.get("retry-after"), now))
            if r.status_code != 200:
                return Result(asset.id, "error", r.status_code, error=f"HTTP {r.status_code}")
            h = hashlib.sha256()
            n = 0
            data = bytearray()
            with open(tmp, "wb") as f:
                async for chunk in r.aiter_bytes(STREAM_CHUNK):
                    n += len(chunk)
                    if n > store.MAX_BYTES:
                        raise store.InvalidImage("demasiado grande")
                    await bucket.consume(len(chunk))
                    h.update(chunk)
                    f.write(chunk)
                    data.extend(chunk)
            checked = store.check(bytes(data), r.headers.get("content-type"))
            res = Result(asset.id, "ok", 200, sha=h.hexdigest(), tmp=tmp, nbytes=n, checked=checked,
                         etag=r.headers.get("etag"), last_modified=r.headers.get("last-modified"))
        q = store.ARCHIVE_WEBP.get(asset.source)
        if q and checked.ext != "webp":
            ar = await asyncio.to_thread(store.archive_webp, tmp, q)
            res.tmp, res.stored = ar.tmp, ar
        return res
    except store.InvalidImage as e:
        tmp.unlink(missing_ok=True)
        return Result(asset.id, "error", 200, error=f"imagen inválida: {e}")
    except (httpx.HTTPError, OSError) as e:
        tmp.unlink(missing_ok=True)
        tmp.with_suffix(".webp.part").unlink(missing_ok=True)
        return Result(asset.id, "error", None, error=f"{type(e).__name__}: {e}"[:300])


async def _apply(db, asset: ImageAsset, res: Result, host: ImageHost, now: datetime, placeholders: set, st: Stats) -> None:
    asset.last_http_status = res.status
    if res.kind == "ok":
        host.consecutive_failures = 0
        host.backoff_level = 0
        if (asset.source, res.sha) in placeholders:
            res.tmp.unlink(missing_ok=True)
            res = Result(asset.id, "error", 200, error="la fuente mandó su imagen de «no disponible»")
        else:
            ar = res.stored
            ext = ar.ext if ar else res.checked.ext
            store.keep(res.tmp, asset.source, res.sha, ext)
            v = (await db.execute(select(ImageVersion).where(ImageVersion.asset_id == asset.id,
                                                             ImageVersion.sha256 == res.sha))).scalar_one_or_none()
            if v is None:
                v = ImageVersion(asset_id=asset.id, source=asset.source, sha256=res.sha, ext=ext,
                                 bytes=ar.bytes if ar else res.nbytes, source_bytes=res.nbytes,
                                 stored_sha256=ar.sha256 if ar else None,
                                 width=res.checked.width, height=res.checked.height,
                                 content_type=ar.content_type if ar else res.checked.content_type,
                                 source_url=asset.source_url, etag=res.etag, last_modified=res.last_modified, fetched_at=now)
                db.add(v)
                await db.flush()
            asset.current_version_id = v.id
            asset.status, asset.attempts, asset.last_error, asset.next_attempt_at = "ok", 0, None, None
            asset.etag, asset.last_modified, asset.last_checked_at = res.etag, res.last_modified, now
            if asset.role == "primary":       # TCGplayer copies of MTG cards are a backup: nothing shows them
                await variants.ensure(db, res.sha, asset.source, ext)
            await db.flush()
            await variants.publish(db, asset.id)
            st.downloaded += 1
            st.bytes += res.nbytes
            return
    if res.kind == "not_modified":
        host.consecutive_failures = 0
        asset.last_checked_at = now
        st.not_modified += 1
        return
    if res.kind == "gone":
        host.consecutive_failures = 0
        asset.status, asset.last_error, asset.last_checked_at = "source_gone", f"HTTP {res.status}", now
        st.gone += 1
        return
    if res.kind == "throttled":
        wait = res.retry_after if res.retry_after is not None else min(30 * 2 ** host.backoff_level, 3600)
        host.backoff_level += 1
        host.paused_until = now + timedelta(seconds=wait)
        host.pause_reason = f"HTTP {res.status}: esperar {int(wait)} s"
        asset.next_attempt_at = host.paused_until
        st.throttled += 1
        return
    # error
    host.consecutive_failures += 1
    asset.attempts += 1
    asset.last_error = res.error
    if asset.status != "ok":                         # a failed re-check keeps the good local copy
        asset.status = "failed"
    asset.next_attempt_at = now + timedelta(seconds=min(60 * 2 ** asset.attempts, 86400))
    st.failed += 1
    if host.consecutive_failures >= CIRCUIT_FAILURES:
        host.paused_until = now + CIRCUIT_PAUSE
        host.pause_reason = f"{host.consecutive_failures} fallas seguidas: pausa de 1 h"
        host.consecutive_failures = 0
        if host.host not in st.hosts_paused:
            st.hosts_paused.append(host.host)


def due_query(now: datetime, sources: list[str], ids: list[int] | None = None):
    q = select(ImageAsset)
    if ids is not None:
        return q.where(ImageAsset.id.in_(ids))
    return (q.where(ImageAsset.status.in_(("pending", "failed")), ImageAsset.attempts < MAX_ATTEMPTS,
                    (ImageAsset.next_attempt_at.is_(None)) | (ImageAsset.next_attempt_at <= now),
                    ImageAsset.source.in_(sources))
            .order_by(ImageAsset.priority, ImageAsset.game_rank, ImageAsset.id))


async def run(session_factory, *, limit: int | None = None, source: str | None = None, ids: list[int] | None = None,
              conditional: bool = False, budget_s: float = 540, ignore_enabled: bool = False,
              transport: httpx.AsyncBaseTransport | None = None, now_fn=datetime.utcnow) -> Stats:
    """Download due assets (or the given `ids`, for re-checks). Commits after every chunk."""
    st = Stats()
    started = asyncio.get_running_loop().time()
    async with session_factory() as db:
        g = await gate(db, now_fn(), ignore_enabled)
        if not g.ok:
            st.stopped = g.reason
            return st
        contact = await get_setting(db, "image_mirror_contact")
        bucket = ByteBucket(int(await get_setting(db, "image_mirror_bandwidth_kbps")) * 1000)
        throttles = {s.host: HostThrottle(float(await get_setting(db, s.rate_setting)), s.max_concurrency) for s in SOURCES.values()}
        placeholders = {(p.source, p.sha256) for p in (await db.execute(select(ImagePlaceholder))).scalars()}
    clients = {s.host: httpx.AsyncClient(transport=transport, timeout=httpx.Timeout(60, connect=10), follow_redirects=True)
               for s in SOURCES.values()}
    todo_ids = list(ids) if ids is not None else None
    try:
        while True:
            if limit is not None and st.downloaded + st.failed + st.gone + st.not_modified >= limit:
                break
            if asyncio.get_running_loop().time() - started > budget_s:
                st.stopped = "time_budget"
                break
            now = now_fn()
            async with session_factory() as db:
                g = await gate(db, now, ignore_enabled)
                if not g.ok:
                    st.stopped = g.reason
                    break
                hosts = await _hosts(db, now)
                open_sources = [n for n, s in SOURCES.items() if (source is None or n == source)
                                and not (hosts[s.host].paused_until and hosts[s.host].paused_until > now)]
                if not open_sources:
                    st.stopped = "hosts_paused"
                    await db.commit()
                    break
                size = CHUNK if limit is None else min(CHUNK, limit - (st.downloaded + st.failed + st.gone + st.not_modified))
                if todo_ids is not None:
                    batch_ids, todo_ids = todo_ids[:size], todo_ids[size:]
                    if not batch_ids:
                        break
                    assets = (await db.execute(due_query(now, open_sources, batch_ids))).scalars().all()
                else:
                    assets = (await db.execute(due_query(now, open_sources).limit(size))).scalars().all()
                if not assets:
                    await db.commit()
                    break
                by_host = {a.id: SOURCES[a.source].host for a in assets}
                paused_now: set[str] = set()

                async def one(a: ImageAsset) -> Result | None:
                    host = by_host[a.id]
                    t = throttles[host]
                    async with t.slots:
                        if host in paused_now:
                            return None
                        await t.limiter.acquire()
                        res = await _download(clients[host], a, _headers(contact, a, conditional), bucket, now_fn())
                        if res.kind == "throttled":
                            paused_now.add(host)
                        return res

                results = await asyncio.gather(*(one(a) for a in assets))
                amap = {a.id: a for a in assets}
                for res in results:
                    if res is None:
                        continue
                    a = amap[res.asset_id]
                    await _apply(db, a, res, hosts[by_host[a.id]], now_fn(), placeholders, st)
                await db.commit()
                st.chunks += 1
    finally:
        for c in clients.values():
            await c.aclose()
    return st
