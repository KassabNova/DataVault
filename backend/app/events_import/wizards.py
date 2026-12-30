"""Wizards Store & Event Locator adapter (E9 task 7, R5).

The store page ``https://locator.wizards.com/store/<id>`` is a React Router app. Its server-rendered HTML
carries the page data as a turbo-stream payload (``streamController.enqueue("…")``): a flat JSON array where
objects are ``{"_<key index>": <value index>}``. We decode it and read
``loaderData → routes → ($lang).search → selectedStoreEvents``. If that path or the store id isn't there
the page changed shape: ``SourceChanged`` is raised and nothing is touched."""
from __future__ import annotations

import json
import re
from dataclasses import dataclass, field
from datetime import datetime, timedelta

URL = "https://locator.wizards.com/store/{store_id}"
USER_AGENT = "SectorSeven/1.0 (store calendar; contacto: hola@sectorseven.mx)"
DEFAULT_HOURS = 4


class SourceChanged(Exception):
    pass


@dataclass
class External:
    external_id: str
    title: str
    starts_at: datetime                 # UTC, naive
    ends_at: datetime
    game_id: str | None
    format: str | None
    fee_cents: int
    capacity: int | None
    description: str | None
    url: str
    raw: dict = field(default_factory=dict)


def _decode(payload: list):
    memo: dict[int, object] = {}

    def res(i):
        if not isinstance(i, int) or i < 0:
            return None
        if i in memo:
            return memo[i]
        v = payload[i]
        if isinstance(v, dict):
            out: dict = {}
            memo[i] = out
            for k, vi in v.items():
                if k.startswith("_") and k[1:].isdigit():
                    out[payload[int(k[1:])]] = res(vi)
            return out
        if isinstance(v, list):
            if v and isinstance(v[0], str) and len(v[0]) == 1:   # turbo-stream typed values (dates, promises…)
                return v
            out_l: list = []
            memo[i] = out_l
            out_l.extend(res(x) for x in v)
            return out_l
        return v
    return res(0)


def _game(e: dict) -> str | None:
    fmt = ((e.get("eventFormat") or {}).get("name") or "").lower()
    title = (e.get("title") or "").lower()
    if "dungeons" in fmt or "d&d" in title or "dungeons" in title:
        return None                      # D&D nights: an event, but not a card game in the catalog
    return "mtg"


def parse(html: str, store_id: str) -> list[External]:
    chunks = re.findall(r'streamController\.enqueue\((".*?")\);', html, re.S)
    if not chunks:
        raise SourceChanged("la página del localizador ya no trae datos de eventos")
    try:
        root = _decode(json.loads(json.loads(chunks[0])))
        route = root["loaderData"]["routes"] if "routes" in root["loaderData"] else root["loaderData"]
        page = next(v for k, v in route.items() if k.endswith("search") and isinstance(v, dict) and "selectedStoreEvents" in v)
        events = page["selectedStoreEvents"]
    except Exception as exc:  # noqa: BLE001
        raise SourceChanged(f"cambió la estructura de la página del localizador ({type(exc).__name__})") from exc
    if not isinstance(events, list):
        raise SourceChanged("la lista de eventos no tiene el formato esperado")
    out = []
    for e in events:
        if not isinstance(e, dict) or not e.get("id") or not e.get("scheduledStartTime"):
            continue
        org = e.get("organization") or {}
        if str(org.get("id", store_id)) != str(store_id) or e.get("status") not in (None, "SCHEDULED") or e.get("isOnline"):
            continue
        start = datetime.fromisoformat(e["scheduledStartTime"][:19])
        fee = e.get("entryFee") or {}
        amount = fee.get("amount") or 0
        out.append(External(
            external_id=str(e["id"]), title=(e.get("title") or "Evento de Magic").strip()[:120], starts_at=start,
            ends_at=start + timedelta(hours=DEFAULT_HOURS), game_id=_game(e),
            format=((e.get("eventFormat") or {}).get("name") or None), fee_cents=int(round(float(amount) * 100)) if fee.get("currency") in (None, "MXN") else 0,
            capacity=e.get("capacity") or None, description=(e.get("description") or None),
            url=f"https://locator.wizards.com/events/{e['id']}",
            raw={k: e.get(k) for k in ("id", "title", "scheduledStartTime", "capacity", "description", "status", "rulesEnforcementLevel")}))
    return out


def fetch(store_id: str, timeout: float = 20.0) -> list[External]:
    import urllib.request
    req = urllib.request.Request(URL.format(store_id=store_id), headers={"User-Agent": USER_AGENT, "Accept-Language": "es-MX,es;q=0.9"})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        html = r.read(5_000_000).decode("utf-8", "replace")
    return parse(html, store_id)
