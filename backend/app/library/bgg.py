"""BoardGameGeek XML API2 adapter (E10 task 6). Needs a registered application token
(setting `bgg_api_token`); without one the game editor is manual only."""
from __future__ import annotations

import html
import re
import xml.etree.ElementTree as ET

import httpx

BASE = "https://boardgamegeek.com/xmlapi2"
UA = "SectorSevenStore/1.0 (+https://sectorseven.mx; contacto@sectorseven.mx)"


class BggError(RuntimeError):
    pass


def _client(token: str, transport: httpx.AsyncBaseTransport | None = None) -> httpx.AsyncClient:
    return httpx.AsyncClient(base_url=BASE, timeout=15, transport=transport,
                             headers={"Authorization": f"Bearer {token}", "User-Agent": UA})


def parse_search(xml: str) -> list[dict]:
    root = ET.fromstring(xml)
    out = []
    for it in root.findall("item"):
        name = it.find("name")
        year = it.find("yearpublished")
        out.append({"bgg_id": int(it.get("id")), "title": name.get("value") if name is not None else "",
                    "year": int(year.get("value")) if year is not None and year.get("value", "").isdigit() else None})
    return out


def _int(el) -> int | None:
    v = el.get("value") if el is not None else None
    return int(v) if v and v.lstrip("-").isdigit() and int(v) > 0 else None


def parse_thing(xml: str) -> dict:
    it = ET.fromstring(xml).find("item")
    if it is None:
        raise BggError("BoardGameGeek no encontró ese juego")
    primary = next((n.get("value") for n in it.findall("name") if n.get("type") == "primary"), "")
    desc = html.unescape(it.findtext("description") or "").replace("&#10;", "\n").strip()
    weight = it.find("statistics/ratings/averageweight")
    best = []
    for poll in it.findall("poll"):
        if poll.get("name") != "suggested_numplayers":
            continue
        for res in poll.findall("results"):
            votes = {r.get("value"): int(r.get("numvotes") or 0) for r in res.findall("result")}
            if votes.get("Best", 0) and votes["Best"] >= max(votes.values()) and res.get("numplayers", "").isdigit():
                best.append(int(res.get("numplayers")))
    tags = [l.get("value") for l in it.findall("link") if l.get("type") in ("boardgamemechanic", "boardgamecategory")]
    w = float(weight.get("value")) if weight is not None and weight.get("value") else None
    return {"bgg_id": int(it.get("id")), "title": primary, "cover_url": it.findtext("image") or it.findtext("thumbnail"),
            "summary": re.split(r"(?<=[.!?])\s", desc, 1)[0][:240] if desc else None, "description_md": desc or None,
            "players_min": _int(it.find("minplayers")), "players_max": _int(it.find("maxplayers")), "players_best": best,
            "minutes_min": _int(it.find("minplaytime")) or _int(it.find("playingtime")),
            "minutes_max": _int(it.find("maxplaytime")) or _int(it.find("playingtime")), "age_min": _int(it.find("minage")),
            "complexity": round(w, 2) if w else None, "tags": tags[:12]}


async def search(token: str, title: str, transport=None) -> list[dict]:
    async with _client(token, transport) as c:
        r = await c.get("/search", params={"query": title, "type": "boardgame"})
        if r.status_code in (401, 403):
            raise BggError("el token de BoardGameGeek no es válido")
        r.raise_for_status()
        return parse_search(r.text)[:20]


async def thing(token: str, bgg_id: int, transport=None) -> dict:
    async with _client(token, transport) as c:
        r = await c.get("/thing", params={"id": bgg_id, "stats": 1})
        if r.status_code in (401, 403):
            raise BggError("el token de BoardGameGeek no es válido")
        r.raise_for_status()
        return parse_thing(r.text)
