"""CSV inventory import (E6 R3).

parse() detects the format from the header row, normalizes each row and
matches it to a card (or, for sealed rows, a SKU). Nothing changes until the
batch is confirmed, which adds every matched row through the inventory service
with reason `import`, in one transaction.

Prices: only the store template carries MXN prices. Purchase prices in
ManaBox/Moxfield/TCGplayer exports are in the exporter's currency (usually
USD), so they're ignored; new SKUs get the suggested shelf price.
"""
from __future__ import annotations

import csv
import io
import re
from dataclasses import dataclass

from sqlalchemy import func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.card import Card
from app.models.game import CardSet
from app.money import to_cents

MAX_ROWS = 5000


def _key(h: str) -> str:
    return re.sub(r"[^a-z0-9]", "", h.lower())


FORMATS: dict[str, dict[str, list[str]]] = {
    # format: field -> header names (normalized) in priority order
    "store_sealed": {"code": ["barcode", "codigo", "code", "sku"], "quantity": ["quantity", "cantidad", "qty"],
                     "cost": ["cost", "costo"], "price": ["price", "precio"]},
    "store": {"game": ["game", "juego"], "set": ["set"], "number": ["number", "numero"], "name": ["name", "nombre"],
              "condition": ["condition", "condicion"], "language": ["language", "idioma"], "finish": ["finish", "acabado"],
              "quantity": ["quantity", "cantidad"], "price": ["price", "precio"], "cost": ["cost", "costo"]},
    "manabox": {"name": ["name"], "set": ["setcode"], "set_name": ["setname"], "number": ["collectornumber"],
                "foil": ["foil"], "quantity": ["quantity"], "condition": ["condition"], "language": ["language"],
                "scryfall_id": ["scryfallid"]},
    "tcgplayer": {"product_line": ["productline"], "set_name": ["setname"], "name": ["productname"], "number": ["number"],
                  "condition": ["condition"], "printing": ["printing"], "quantity": ["totalquantity", "quantity", "addtoquantity"],
                  "tcgplayer_id": ["tcgplayerid", "productid"]},
    "moxfield": {"quantity": ["count"], "name": ["name"], "set": ["edition"], "condition": ["condition"],
                 "language": ["language"], "foil": ["foil"], "number": ["collectornumber"]},
    "delver": {"name": ["name"], "set": ["edition"], "number": ["collectorsnumber"], "foil": ["foil"],
               "quantity": ["quantity"], "condition": ["condition"], "language": ["language"]},
}
SIGNATURES = [  # (format, headers that must all be present)
    ("tcgplayer", {"productline", "productname"}),
    ("manabox", {"setcode", "collectornumber", "manaboxid"}),
    ("manabox", {"setcode", "collectornumber", "scryfallid"}),
    ("moxfield", {"count", "edition", "tradelistcount"}),
    ("moxfield", {"count", "edition"}),
    ("delver", {"edition", "collectorsnumber"}),
    ("store", {"game", "set", "number"}),
    ("store", {"juego", "set", "numero"}),
    ("store_sealed", {"barcode", "quantity"}),
    ("store_sealed", {"codigo", "cantidad"}),
    ("store_sealed", {"sku", "quantity"}),
]
LABELS = {"tcgplayer": "TCGplayer", "manabox": "ManaBox", "moxfield": "Moxfield", "delver": "Delver Lens",
          "store": "Plantilla de la tienda (cartas)", "store_sealed": "Plantilla de la tienda (producto)"}
MTG_ONLY = {"manabox", "moxfield", "delver"}
PRODUCT_LINES = {"magic": "mtg", "magicthegathering": "mtg", "pokemon": "pokemon", "lorcana": "lorcana",
                 "disneylorcana": "lorcana", "fleshandblood": "fab", "fleshandbloodtcg": "fab", "onepiececardgame": "onepiece",
                 "yugioh": "yugioh", "starwarsunlimited": "swu", "riftboundleagueoflegendstradingcardgame": "riftbound",
                 "riftbound": "riftbound"}

CONDITIONS = {"nm": "NM", "nearmint": "NM", "m": "NM", "mint": "NM", "lp": "LP", "lightlyplayed": "LP", "sp": "LP",
              "ex": "LP", "excellent": "LP", "slightlyplayed": "LP", "good": "MP", "mp": "MP", "moderatelyplayed": "MP",
              "played": "MP", "pl": "MP", "hp": "HP", "heavilyplayed": "HP", "poor": "DMG", "dmg": "DMG", "damaged": "DMG"}
LANGUAGES = {"english": "en", "en": "en", "spanish": "es", "es": "es", "espanol": "es", "japanese": "ja", "ja": "ja", "jp": "ja",
             "french": "fr", "fr": "fr", "german": "de", "de": "de", "italian": "it", "it": "it", "portuguese": "pt", "pt": "pt",
             "chinesesimplified": "zh", "chinese": "zh", "zh": "zh", "korean": "ko", "ko": "ko", "russian": "ru", "ru": "ru"}


class CsvImportError(ValueError):
    pass


def detect(headers: list[str]) -> str:
    keys = {_key(h) for h in headers}
    for fmt, needed in SIGNATURES:
        if needed <= keys:
            return fmt
    raise CsvImportError("no reconocimos el formato; usa ManaBox, TCGplayer, Moxfield, Delver Lens o la plantilla de la tienda")


def _condition(raw: str) -> str | None:
    k = _key(raw or "")
    k = re.sub(r"(foil|holofoil|nonfoil)$", "", k)
    return CONDITIONS.get(k, "NM" if not k else None)


def _finish(fmt: str, rec: dict) -> str:
    if fmt == "tcgplayer":
        p = _key(rec.get("printing", "")) + _key(rec.get("condition", ""))
        return "foil" if "foil" in p and "nonfoil" not in p else "normal"
    raw = _key(rec.get("finish") or rec.get("foil") or "")
    return {"foil": "foil", "true": "foil", "yes": "foil", "1": "foil", "etched": "etched", "etchedfoil": "etched"}.get(raw, "normal")


def _int(raw: str | None, default: int | None = None) -> int | None:
    try:
        return int(float(str(raw).strip())) if raw not in (None, "") else default
    except ValueError:
        return None


def parse(text: str) -> tuple[str, list[dict]]:
    """Format and normalized rows (not yet matched)."""
    text = text.lstrip("\ufeff")
    sample = text[:4096]
    try:
        dialect = csv.Sniffer().sniff(sample, delimiters=",;\t")
    except csv.Error:
        dialect = csv.excel
    reader = csv.DictReader(io.StringIO(text), dialect=dialect)
    if not reader.fieldnames:
        raise CsvImportError("el archivo está vacío")
    fmt = detect(reader.fieldnames)
    by_key = {_key(h): h for h in reader.fieldnames}
    spec = FORMATS[fmt]
    rows = []
    for n, raw in enumerate(reader, start=2):
        if n - 1 > MAX_ROWS:
            raise CsvImportError(f"máximo {MAX_ROWS} filas por archivo")
        rec = {}
        for fld, names in spec.items():
            col = next((by_key[k] for k in names if k in by_key), None)
            rec[fld] = (raw.get(col) or "").strip() if col else ""
        if not any(rec.values()):
            continue
        row = {"line": n, "raw": {k: v for k, v in raw.items() if k}, "status": "pending", "error": None,
               "quantity": _int(rec.get("quantity"), 1)}
        if row["quantity"] is None or row["quantity"] < 1:
            row.update(status="error", error="cantidad inválida")
        if fmt == "store_sealed":
            row.update(kind="sku", code=rec["code"], cost_cents=to_cents(rec.get("cost") or None),
                       price_cents=to_cents(rec.get("price") or None))
            if not rec["code"]:
                row.update(status="error", error="falta el código de barras o SKU")
        else:
            cond = _condition(rec.get("condition", ""))
            game = "mtg" if fmt in MTG_ONLY else PRODUCT_LINES.get(_key(rec.get("product_line", ""))) if fmt == "tcgplayer" \
                else (rec.get("game") or "").lower() or None
            row.update(kind="card", game=game, set=rec.get("set") or "", set_name=rec.get("set_name") or "",
                       number=rec.get("number") or "", name=rec.get("name") or "", condition=cond or "NM",
                       language=LANGUAGES.get(_key(rec.get("language", "")), "en" if not rec.get("language") else None),
                       finish=_finish(fmt, rec), tcgplayer_id=_int(rec.get("tcgplayer_id")),
                       price_cents=to_cents(rec.get("price") or None) if fmt == "store" else None,
                       cost_cents=to_cents(rec.get("cost") or None) if fmt == "store" else None)
            if cond is None:
                row.update(status="error", error=f"condición desconocida: {rec.get('condition')}")
            elif row["language"] is None:
                row.update(status="error", error=f"idioma desconocido: {rec.get('language')}")
            elif not (row["name"] or row["number"] or row["tcgplayer_id"]):
                row.update(status="error", error="falta el nombre o el número de la carta")
        rows.append(row)
    if not rows:
        raise CsvImportError("el archivo no tiene filas")
    return fmt, rows


@dataclass
class Match:
    status: str  # matched | ambiguous | unmatched
    card_id: str | None = None
    candidates: list[dict] | None = None


def _card(c: Card) -> dict:
    return {"id": c.id, "name": c.name_en, "set_id": c.set_id, "number": c.collector_number, "rarity": c.rarity,
            "image_url": c.image_url_small}


async def _sets(db, game: str | None, code: str, name: str) -> list[str]:
    if not (code or name):
        return []
    q = select(CardSet.id)
    if game:
        q = q.where(CardSet.game_id == game)
    conds = []
    if code:
        conds += [func.lower(CardSet.code) == code.lower(), func.lower(CardSet.abbreviation) == code.lower()]
    if name:
        conds.append(func.lower(CardSet.name) == name.lower())
    rows = (await db.execute(q.where(or_(*conds)))).scalars().all()
    if not rows and code and not name:  # store template may give the set name in "set"
        rows = (await db.execute(select(CardSet.id).where(func.lower(CardSet.name) == code.lower(),
                                                          *([CardSet.game_id == game] if game else []))) ).scalars().all()
    return rows


async def match_card(db: AsyncSession, row: dict) -> Match:
    live = Card.delisted_at.is_(None)
    if row.get("tcgplayer_id"):
        c = (await db.execute(select(Card).where(Card.tcgplayer_id == row["tcgplayer_id"]))).scalars().first()
        if c:
            return Match("matched", c.id)
    sets = await _sets(db, row.get("game"), row.get("set", ""), row.get("set_name", ""))
    number, name = row.get("number", ""), row.get("name", "")
    if sets and number:
        found = (await db.execute(select(Card).where(Card.set_id.in_(sets), Card.collector_number == number, live))).scalars().all()
        if not found and number.lstrip("0") != number:
            found = (await db.execute(select(Card).where(Card.set_id.in_(sets), Card.collector_number == number.lstrip("0"), live))).scalars().all()
        if not found:  # Riftbound and others number cards "001/298"
            found = (await db.execute(select(Card).where(Card.set_id.in_(sets), Card.collector_number.like(f"{number}/%"), live))).scalars().all()
        if len(found) == 1:
            return Match("matched", found[0].id)
    if name:
        q = select(Card).where(func.lower(Card.name_en) == name.lower(), live)
        if sets:
            in_set = (await db.execute(q.where(Card.set_id.in_(sets)).limit(10))).scalars().all()
            if len(in_set) == 1:
                return Match("matched", in_set[0].id)
            if in_set:
                return Match("ambiguous", candidates=[_card(c) for c in in_set])
        if row.get("game"):
            q = q.where(Card.game_id == row["game"])
        found = (await db.execute(q.limit(12))).scalars().all()
        if len(found) == 1:
            return Match("matched", found[0].id)
        if found:
            return Match("ambiguous", candidates=[_card(c) for c in found])
    return Match("unmatched")


async def resolve(db: AsyncSession, rows: list[dict]) -> list[dict]:
    from app.services.skus import lookup
    for row in rows:
        if row["status"] == "error":
            continue
        if row["kind"] == "sku":
            sku = await lookup(db, row["code"])
            if sku is None:
                row.update(status="unmatched", error="no hay producto con ese código; créalo en Productos")
            else:
                row.update(status="matched", sku_id=sku.id, match={"name": sku.name, "code": sku.code})
            continue
        m = await match_card(db, row)
        row["status"], row["candidates"] = m.status, m.candidates
        if m.card_id:
            row["card_id"] = m.card_id
            row["match"] = _card(await db.get(Card, m.card_id))
    return rows


def skipped_csv(rows: list[dict]) -> str:
    skipped = [r for r in rows if r["status"] != "imported"]
    headers = list(dict.fromkeys(k for r in skipped for k in r["raw"]))
    buf = io.StringIO()
    w = csv.writer(buf)
    w.writerow(["linea", "motivo", *headers])
    reasons = {"unmatched": "sin coincidencia", "ambiguous": "elige la carta", "skipped": "omitida", "error": ""}
    for r in skipped:
        w.writerow([r["line"], r.get("error") or reasons.get(r["status"], r["status"]), *[r["raw"].get(h, "") for h in headers]])
    return buf.getvalue()
