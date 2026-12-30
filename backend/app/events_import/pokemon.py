"""Play! Pokémon events (E9 task 8, R6.2 fallback).

The official locator (events.pokemon.com) sits behind a bot-protection wall (Incapsula): automated requests
get a challenge page, not data, and getting around that isn't something we do. So Play! Pokémon events are
entered by staff: they paste what the event page shows (copied text and/or its URL) and this parser
pre-fills the form. The sanctioned tournament id (``YY-MM-NNNNNN``) links the event, so the same event
can't be entered twice, and the shop shows it as «Oficial Play! Pokémon»."""
from __future__ import annotations

import re
from datetime import date, datetime

ID_RE = re.compile(r"\b(\d{2}-\d{2}-\d{6})\b")
MONTHS = {m: i + 1 for i, m in enumerate(["january", "february", "march", "april", "may", "june", "july", "august", "september", "october",
                                            "november", "december"])}
MONTHS |= {m: i + 1 for i, m in enumerate(["enero", "febrero", "marzo", "abril", "mayo", "junio", "julio", "agosto", "septiembre",
                                             "octubre", "noviembre", "diciembre"])}
MONTHS |= {k[:3]: v for k, v in list(MONTHS.items())}
KINDS = [("league cup", "tournament", "League Cup"), ("league challenge", "tournament", "League Challenge"),
         ("prerelease", "release", "Prerelease"), ("presentación", "release", "Prerelease"), ("premier", "tournament", "Premier Challenge"),
         ("regional", "tournament", "Regional"), ("league", "league", "Liga Pokémon"), ("liga", "league", "Liga Pokémon")]
FORMAT_WORDS = ("Standard", "Expanded", "Estándar", "Expandido", "Limited", "Sealed")


def _date(text: str, today: date) -> date | None:
    t = text.lower()
    m = re.search(r"\b(" + "|".join(sorted(MONTHS, key=len, reverse=True)) + r")\.?\s+(\d{1,2}),?\s+(\d{4})", t)      # January 10, 2027
    if m:
        return date(int(m.group(3)), MONTHS[m.group(1)], int(m.group(2)))
    m = re.search(r"\b(\d{1,2})\s+de\s+(" + "|".join(sorted(MONTHS, key=len, reverse=True)) + r")\.?(?:\s+de)?\s+(\d{4})", t)  # 10 de enero de 2027
    if m:
        return date(int(m.group(3)), MONTHS[m.group(2)], int(m.group(1)))
    m = re.search(r"\b(\d{4})-(\d{2})-(\d{2})\b", t)
    if m:
        return date(int(m.group(1)), int(m.group(2)), int(m.group(3)))
    m = re.search(r"\b(\d{1,2})/(\d{1,2})/(\d{4})\b", t)                  # 10/01/2027 (day first, as in Mexico)
    if m:
        d, mo = int(m.group(1)), int(m.group(2))
        if mo > 12:                   # clearly month first
            d, mo = mo, d
        try:
            return date(int(m.group(3)), mo, d)
        except ValueError:
            return None
    return None


def _time(text: str) -> str | None:
    m = re.search(r"\b(\d{1,2}):(\d{2})\s*([ap])\.?\s*m\.?", text, re.I)
    if m:
        h = int(m.group(1)) % 12 + (12 if m.group(3).lower() == "p" else 0)
        return f"{h:02d}:{m.group(2)}"
    m = re.search(r"\b([01]?\d|2[0-3]):([0-5]\d)\s*(?:h|hrs?)?\b", text)
    return f"{int(m.group(1)):02d}:{m.group(2)}" if m else None


def parse(text: str = "", url: str = "", today: date | None = None) -> dict:
    """Whatever can be read from the pasted text/URL. Keys missing from the result weren't found."""
    today = today or datetime.utcnow().date()
    blob = f"{text}\n{url}"
    out: dict = {"game_id": "pokemon", "kind": "tournament", "found": []}
    m = ID_RE.search(blob)
    if m:
        out["pokemon_id"] = m.group(1); out["found"].append("id")
    low = text.lower()
    for key, kind, label in KINDS:
        if key in low:
            out["kind"], out["category"] = kind, label
            break
    lines = [l.strip() for l in text.splitlines() if l.strip()]
    title = next((l for l in lines if any(k in l.lower() for k, _, _ in KINDS) and len(l) < 90), None) or (lines[0][:90] if lines else None)
    if title:
        out["title"] = title; out["found"].append("title")
    d = _date(text, today)
    if d:
        out["day"] = d.isoformat(); out["found"].append("date")
    t = _time(text)
    if t:
        out["start"] = t; out["found"].append("time")
    fmt = next((w for w in FORMAT_WORDS if re.search(rf"\b{w}\b", text, re.I)), None)
    if fmt:
        out["format"] = {"Estándar": "Standard", "Expandido": "Expanded"}.get(fmt, fmt)
    m = re.search(r"(?:\$\s*(\d{1,5}(?:[.,]\d{2})?)|(\d{1,5}(?:[.,]\d{2})?)\s*(?:mxn|pesos))", text, re.I)
    if m:
        out["entry_fee_cents"] = round(float((m.group(1) or m.group(2)).replace(",", ".")) * 100); out["found"].append("fee")
    m = re.search(r"(?:capacity|cupo|max(?:imum)? players|jugadores máximos?)\D{0,12}(\d{1,3})", text, re.I)
    if m:
        out["capacity"] = int(m.group(1))
    return out
