"""Printed code reader (E5 task 3).

Reads the set code and collector number printed at the bottom of a card from a scanner image, and
turns them into catalog card ids. The OCR (RapidOCR, ONNX) only runs in the Docker image (glibc ≥ 2.28);
the parsers and the lookup are plain Python and are unit-tested everywhere.

Printed formats handled:
- Riftbound:  ``OGN • 168/298``  (set code · number/total; signature/overnumbered variants carry ``*`` or a number above the total)
- MTG 2015+:  ``C 0249`` over ``EOE • EN``  (rarity + number, then set code • language)
- Pokémon:    ``168/198``  (number/total, no set code text; the total narrows the sets)
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field

# Card height after normalisation: 88 mm at 300 dpi. Scans at any resolution are scaled to this first.
CARD_H = 1040
# Where the code is, as fractions of the card (x0, y0, x1, y1), and how much to upscale the strip for OCR.
STRIPS = {"riftbound": ((0.0, 0.86, 1.0, 1.0), 1), "pokemon": ((0.0, 0.86, 1.0, 1.0), 2), "mtg": ((0.0, 0.90, 0.6, 1.0), 2)}

MTG_LANGS = {"EN": "en", "SP": "es", "ES": "es", "JP": "ja", "JA": "ja", "FR": "fr", "DE": "de", "IT": "it",
             "PT": "pt", "KO": "ko", "RU": "ru", "CS": "zhs", "CT": "zht", "PH": "en"}
# Riftbound set codes printed on the card → catalog set id. Unknown codes fall back to number/total matching.
RIFTBOUND_SETS = {"OGN": "riftbound:origins", "OGS": "riftbound:origins:_proving_gro", "SFD": "riftbound:spiritforged",
                  "UNL": "riftbound:unleashed"}

# OCR confusions inside numbers / set codes
_TO_DIGIT = str.maketrans({"O": "0", "o": "0", "D": "0", "Q": "0", "I": "1", "l": "1", "|": "1", "i": "1",
                           "S": "5", "s": "5", "B": "8", "Z": "2", "z": "2", "G": "6", "T": "7"})
_TO_LETTER = str.maketrans({"0": "O", "1": "I", "5": "S", "8": "B", "2": "Z", "6": "G"})
_SEP = r"\s*[•·*.\-+°o]?\s*"


@dataclass
class CodeRead:
    game_id: str
    set_code: str | None = None          # as printed (OGN, EOE)
    number: str | None = None            # as printed, normalised (168, 0249)
    total: str | None = None             # printed set size (298), Riftbound and Pokémon
    language: str | None = None          # MTG only (from the strip)
    rarity: str | None = None            # MTG letter before the number; T = token
    raw: list[str] = field(default_factory=list)

    @property
    def found(self) -> bool:
        return bool(self.number)


def _digits(s: str) -> str:
    return s.translate(_TO_DIGIT)


def _letters(s: str) -> str:
    return s.upper().translate(_TO_LETTER)


def parse(game_id: str, lines: list[str]) -> CodeRead:
    """OCR text lines from the bottom strip → what the card says. Pure; no OCR here."""
    text = " ".join(l.strip() for l in lines if l.strip())
    r = CodeRead(game_id=game_id, raw=list(lines))
    if game_id == "riftbound":
        m = re.search(rf"\b([A-Z0-9]{{3}}){_SEP}([0-9OoIlSBZ|]{{1,3}}\*?)\s*/\s*([0-9OoIlSBZ|]{{2,3}})\b", text)
        if m:
            r.set_code, r.number, r.total = _letters(m.group(1)), _digits(m.group(2)), _digits(m.group(3))
            return r
        m = re.search(r"\b([0-9OoIlSBZ|]{1,3}\*?)\s*/\s*([0-9OoIlSBZ|]{2,3})\b", text)
        if m:
            r.number, r.total = _digits(m.group(1)), _digits(m.group(2))
    elif game_id == "pokemon":
        m = re.search(r"\b([0-9OoIlSBZ|]{1,3}|[A-Z]{1,3}[0-9]{1,3})\s*/\s*([0-9OoIlSBZ|]{2,3}|[A-Z]{1,3}[0-9]{1,3})\b", text)
        if m:
            r.number, r.total = _digits(m.group(1)) if m.group(1)[0].isdigit() else m.group(1), \
                _digits(m.group(2)) if m.group(2)[0].isdigit() else m.group(2)
    elif game_id == "mtg":
        # number: 4 digits, usually glued to the rarity letter (C0249, L0267, T0008 for tokens); the line may be split
        # into "C" and "0249". The copyright year (©2025) is skipped because it's glued to "Wizards" or "&".
        toks = text.replace("·", " ").split()
        for i, tok in enumerate(toks):
            m = re.fullmatch(r"([CURMLTSPcurmltsp])?([0-9OoIlSBZ|]{4})", tok)
            if m and _digits(m.group(2)).isdigit():
                r.number = _digits(m.group(2))
                rar = (m.group(1) or (toks[i - 1] if i and re.fullmatch(r"[CURMLTSP]", toks[i - 1]) else "")).upper()
                r.rarity = rar or None
                break
        langs = "|".join(sorted(MTG_LANGS, key=len, reverse=True))
        m = re.search(rf"\b([A-Z0-9]{{3,5}}){_SEP}({langs})", text.upper())
        if m:
            r.set_code, r.language = _letters(m.group(1)), MTG_LANGS[m.group(2)]
    return r


async def lookup(db, read: CodeRead) -> list[str]:
    """Card ids that match what was read (several when a printed code is shared between printings)."""
    from sqlalchemy import select
    from app.models.card import Card
    if not read.found:
        return []
    q = select(Card.id).where(Card.game_id == read.game_id)
    if read.game_id == "mtg":
        if not read.set_code:
            return []
        n = read.number.lstrip("0") or "0"
        set_id = f"mtg:{'t' if read.rarity == 'T' else ''}{read.set_code.lower()}"   # tokens live in the "t" + set code set
        return list((await db.execute(q.where(Card.set_id == set_id, Card.collector_number == n))).scalars())
    if read.game_id == "riftbound":
        num = f"{int(read.number.rstrip('*') or 0)}{'*' if read.number.endswith('*') else ''}/{int(read.total)}" if read.total else None
        set_id = RIFTBOUND_SETS.get(read.set_code or "")
        if num and set_id:
            ids = list((await db.execute(q.where(Card.set_id == set_id, Card.collector_number == num))).scalars())
            if ids:
                return ids
        if num:   # unknown or misread set code: the number/total is usually unique across sets
            return list((await db.execute(q.where(Card.collector_number == num))).scalars())
        return []
    if read.game_id == "pokemon":
        # TCGCSV numbers Pokémon as printed: "007/165". Try the printed form, zero-padded, and unpadded.
        n, t = read.number, read.total
        forms = {f"{n}/{t}", f"{n.zfill(3)}/{t.zfill(3)}", f"{n.lstrip('0') or '0'}/{t.lstrip('0') or '0'}"} if t and n.isdigit() and t.isdigit() else {n}
        return list((await db.execute(q.where(Card.collector_number.in_(forms)))).scalars())[:20]
    return []


# ---- image side (Pillow + RapidOCR; RapidOCR only inside Docker) ---------------------------------

def card_from_scan(img):
    """Crop a full-page scan to the card (white or black background) and scale it to CARD_H. Pillow only.
    PaperStream's automatic size detection makes this a no-op; the 15 early scans are full A4 pages."""
    from PIL import Image, ImageChops, ImageFilter
    img = img.convert("RGB")
    g = img.convert("L")
    w, h = g.size
    corners = [g.getpixel((5, 5)), g.getpixel((w - 6, 5)), g.getpixel((5, h - 6)), g.getpixel((w - 6, h - 6))]
    bg = sorted(corners)[2]
    diff = ImageChops.difference(g, Image.new("L", g.size, bg)).point(lambda v: 255 if v > 40 else 0).filter(ImageFilter.MedianFilter(5))
    box = diff.getbbox()
    card = img.crop(box) if box else img
    if card.width > card.height:   # landscape: card fed sideways
        card = card.rotate(90, expand=True)
    scale = CARD_H / card.height
    return card.resize((max(1, round(card.width * scale)), CARD_H), Image.LANCZOS)


_engine = None


def _ocr(img) -> list[str]:
    global _engine
    import numpy as np
    if _engine is None:
        from rapidocr_onnxruntime import RapidOCR
        _engine = RapidOCR()
    res, _ = _engine(np.asarray(img))
    # top-to-bottom, left-to-right
    return [t for _, t, _s in sorted(res or [], key=lambda r: (round(r[0][0][1] / 12), r[0][0][0]))]


def read_card(card, game_id: str) -> CodeRead:  # noqa: D401
    """OCR the bottom strip; if nothing parses, try the card upside down (fed the other way)."""
    for rot in (0, 180):
        c = card.rotate(rot) if rot else card
        (x0, y0, x1, y1), up = STRIPS.get(game_id, ((0.0, 0.86, 1.0, 1.0), 1))
        strip = c.crop((int(c.width * x0), int(c.height * y0), int(c.width * x1), c.height if y1 >= 1 else int(c.height * y1)))
        if up > 1:
            strip = strip.resize((strip.width * up, strip.height * up))
        r = parse(game_id, _ocr(strip))
        if r.found:
            return r
    return r
