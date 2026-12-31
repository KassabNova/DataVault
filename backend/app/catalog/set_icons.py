"""E11 task 1 (R3): MTG set symbols, cached locally.

Scryfall's `/sets` lists every set with `icon_svg_uri`. Many sets share a symbol (DMU, PDMU and TDMU all use
`dmu.svg`), so each file is downloaded once and `card_set.icon_path` holds its name. Files live in
`<data_dir>/set-icons/<icon_path>.svg` and are served by `GET /api/v1/public/set-icons/<icon_path>.svg`.
Only missing files are fetched, so after the first run this is one request a day."""
from __future__ import annotations

import asyncio
import re
from pathlib import Path
from urllib.parse import urlparse

import httpx
from sqlalchemy import select

from app.config import settings
from app.models.game import CardSet

SETS_URL = "https://api.scryfall.com/sets"
HEADERS = {"User-Agent": "SectorSeven-TCG/1.0 (sectorseven.mx)", "Accept": "application/json"}
NAME_RE = re.compile(r"^[a-z0-9_-]{1,40}$")
MAX_BYTES = 200_000
PAUSE_S = 0.1          # Scryfall asks for 50–100 ms between requests


def icon_dir() -> Path:
    return Path(settings.data_dir) / "set-icons"


def icon_name(uri: str) -> str | None:
    """https://svgs.scryfall.io/sets/dmu.svg?1700000000 → "dmu"."""
    stem = Path(urlparse(uri).path).stem.lower()
    return stem if NAME_RE.match(stem) else None


def looks_like_svg(body: bytes) -> bool:
    head = body[:500].lstrip().lower()
    return len(body) <= MAX_BYTES and (head.startswith(b"<svg") or head.startswith(b"<?xml")) and b"<svg" in body[:2000].lower()


async def sync(db, client: httpx.AsyncClient | None = None, pause: float = PAUSE_S) -> dict:
    """Point every MTG set at its symbol and download the missing ones. Caller commits."""
    own = client is None
    client = client or httpx.AsyncClient(timeout=30, headers=HEADERS, follow_redirects=True)
    stats = {"sets": 0, "linked": 0, "downloaded": 0, "failed": 0}
    try:
        resp = await client.get(SETS_URL)
        resp.raise_for_status()
        uri_by_code = {s["code"].lower(): s.get("icon_svg_uri") for s in resp.json().get("data", [])}
        folder = icon_dir()
        folder.mkdir(parents=True, exist_ok=True)
        sets = (await db.execute(select(CardSet).where(CardSet.game_id == "mtg"))).scalars().all()
        stats["sets"] = len(sets)
        wanted: dict[str, str] = {}
        for s in sets:
            uri = uri_by_code.get(s.code.lower())
            name = icon_name(uri) if uri else None
            if name:
                s.icon_path = name
                stats["linked"] += 1
                if not (folder / f"{name}.svg").exists():
                    wanted[name] = uri
        for name, uri in wanted.items():
            try:
                r = await client.get(uri)
                r.raise_for_status()
                if not looks_like_svg(r.content):
                    raise ValueError("not an SVG")
                tmp = folder / f".{name}.svg.tmp"
                tmp.write_bytes(r.content)
                tmp.replace(folder / f"{name}.svg")
                stats["downloaded"] += 1
            except (httpx.HTTPError, ValueError):
                stats["failed"] += 1
            await asyncio.sleep(pause)
    finally:
        if own:
            await client.aclose()
    return stats
