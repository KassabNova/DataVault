"""HTTP access to tcgcsv.com (E4 R2.3)."""
from __future__ import annotations

import asyncio
import time
from pathlib import Path

import httpx

from app.config import settings

BASE_URL = "https://tcgcsv.com"
MIN_INTERVAL = 0.1  # never faster than one request every 100 ms


def user_agent() -> str:
    return f"tcg-store-sync/1.0 (+contact: {settings.contact_email})"


class FetchError(RuntimeError):
    def __init__(self, url: str, message: str, status: int | None = None):
        super().__init__(f"{url}: {message}")
        self.url = url
        self.status = status


class TcgcsvClient:
    """Paced client. `interval` is the minimum delay between requests."""

    def __init__(self, interval: float = 1.0, transport: httpx.AsyncBaseTransport | None = None,
                 base_url: str = BASE_URL, retries: int = 3):
        self.interval = max(MIN_INTERVAL, interval)
        self.base_url = base_url
        self.retries = retries
        self.requests_made = 0
        self._last = 0.0
        self._client = httpx.AsyncClient(
            transport=transport, timeout=httpx.Timeout(60, connect=10), follow_redirects=True,
            headers={"User-Agent": user_agent(), "Accept": "text/csv, text/plain, */*"},
        )

    async def __aenter__(self):
        return self

    async def __aexit__(self, *exc):
        await self._client.aclose()

    def url(self, path: str) -> str:
        return f"{self.base_url}/{path.lstrip('/')}"

    async def get(self, path: str) -> bytes:
        url = self.url(path)
        last_error: FetchError | None = None
        for attempt in range(self.retries + 1):
            await self._pace()
            self.requests_made += 1
            try:
                resp = await self._client.get(url)
            except httpx.HTTPError as exc:
                last_error = FetchError(url, f"{type(exc).__name__}: {exc}")
            else:
                if resp.status_code == 200:
                    return resp.content
                last_error = FetchError(url, f"HTTP {resp.status_code}", resp.status_code)
                if resp.status_code not in (429, 500, 502, 503, 504):
                    raise last_error
                retry_after = resp.headers.get("Retry-After", "")
                if retry_after.isdigit():
                    await asyncio.sleep(min(int(retry_after), 300))
            if attempt < self.retries:
                await asyncio.sleep(min(30 * 2 ** attempt, 300) if self.interval >= 1 else 0.2 * 2 ** attempt)
        raise last_error  # type: ignore[misc]

    async def _pace(self) -> None:
        wait = self._last + self.interval - time.monotonic()
        if wait > 0:
            await asyncio.sleep(wait)
        self._last = time.monotonic()

    async def last_updated(self) -> bytes:
        return await self.get("last-updated.txt")

    async def groups(self, category: int) -> bytes:
        return await self.get(f"tcgplayer/{category}/Groups.csv")

    async def products(self, category: int, group_id: int) -> bytes:
        return await self.get(f"tcgplayer/{category}/{group_id}/ProductsAndPrices.csv")


class LocalDirTransport(httpx.AsyncBaseTransport):
    """Serves tcgcsv.com paths from a local folder laid out like the site
    (`last-updated.txt`, `<cat>/Groups.csv`, `<cat>/<group>.csv`). Used by tests
    and for offline runs from a saved snapshot."""

    def __init__(self, root: Path):
        self.root = Path(root)

    async def handle_async_request(self, request: httpx.Request) -> httpx.Response:
        parts = request.url.path.strip("/").split("/")
        if parts == ["last-updated.txt"]:
            f = self.root / "last-updated.txt"
        elif len(parts) == 3 and parts[0] == "tcgplayer" and parts[2] == "Groups.csv":
            f = self.root / parts[1] / "Groups.csv"
        elif len(parts) == 4 and parts[0] == "tcgplayer" and parts[3] == "ProductsAndPrices.csv":
            f = self.root / parts[1] / f"{parts[2]}.csv"
        else:
            return httpx.Response(404)
        return httpx.Response(200, content=f.read_bytes()) if f.exists() else httpx.Response(404)
