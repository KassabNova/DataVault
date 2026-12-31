"""E11 task 1: treatments and print groups (R2, R4.4).

A *treatment* is how a printing looks (Showcase, Borderless, Alternate Art…). A *print group* is the key that ties
together every printing of the same card, for «Otras impresiones».

- TCGCSV games: the treatment is in the product name's parentheses («Kai'Sa (Alternate Art)»). Only words on the
  game's known list count; anything else in parentheses stays part of the name, because for some games it *is*
  the card (Flesh and Blood pitch «(Red)», One Piece character names, Pokémon «(Delta Species)»). Finish words
  (Foil, Holofoil) are dropped: the finish comes from TCGCSV's `subTypeName`.
- MTG: from Scryfall's `frame_effects`, `border_color`, `full_art`, `promo_types` and `lang`; the group is the
  Scryfall `oracle_id`.
- Pokémon: several different cards share a name («Pikachu»), so the group adds a fingerprint of HP, attacks and
  rules text.
"""
from __future__ import annotations

import hashlib
import json
import re
import unicodedata

# --- TCGCSV names ------------------------------------------------------------------------------------------

# Words common to several games. Lower-case key → display label (None = finish word, dropped).
_COMMON = {
    "alternate art": "Alternate Art", "alt art": "Alternate Art", "full art": "Full Art",
    "extended art": "Extended Art", "showcase": "Showcase", "borderless": "Borderless",
    "serialized": "Serialized", "serial numbered": "Serialized", "textured foil": "Textured Foil",
    "oversized": "Oversized", "prerelease": "Prerelease", "prize wall": "Prize Wall",
    "foil": None, "holofoil": None, "non-holo": None, "normal": None,
}
_BY_GAME = {
    "riftbound": {"overnumbered": "Overnumbered", "metal": "Metal", "signature": "Signature", "best of": "Best Of",
                  "champion": "Champion", "starter": "Starter"},
    "pokemon": {"cosmos holo": "Cosmos Holo", "cracked ice holo": "Cracked Ice Holo", "reverse holo": "Reverse Holo",
                "secret": "Secret", "alternate full art": "Alternate Full Art", "shiny": "Shiny",
                "poke ball pattern": "Poké Ball Pattern", "master ball pattern": "Master Ball Pattern",
                "energy symbol pattern": "Energy Symbol Pattern", "pokemon league": "Pokémon League",
                "league promo": "League Promo", "league challenge": "League Challenge", "league cup": "League Cup",
                "regional championships": "Regional Championships", "30th celebration": "30th Celebration",
                "holiday calendar": "Holiday Calendar", "pokemon center exclusive": "Pokémon Center Exclusive",
                "prime": "Prime", "special": "Special", "poke ball": "Poké Ball Pattern"},
    "lorcana": {"enchanted": "Enchanted", "epic": "Epic", "iconic": "Iconic", "store championship": "Store Championship",
                "disney cruise promo": "Disney Cruise Promo", "gift box promo": "Gift Box Promo"},
    "onepiece": {"parallel": "Parallel", "sp": "SP", "manga": "Manga", "gold": "Gold", "reprint": "Reprint",
                 "pirate foil": "Pirate Foil", "jolly roger foil": "Jolly Roger Foil"},
    "swu": {"hyperspace": "Hyperspace", "hyperspace foil": "Hyperspace", "prestige": "Prestige",
            "prestige foil": "Prestige", "showcase": "Showcase"},
    "fab": {"golden": "Golden", "marvel": "Marvel", "rainbow": None, "cold foil": None},
    "yugioh": {r: r.title().replace("'S", "'s") for r in (
        "quarter century secret rare", "platinum secret rare", "secret rare", "starlight rare", "ultra rare",
        "super rare", "ghost rare", "mosaic rare", "collector's rare", "starfoil", "shatterfoil",
        "emblazoned secret rare", "duel terminal")} | {
        "utr": "Ultimate Rare", "pur": "Prismatic Ultimate Rare", "pcr": "Prismatic Collector's Rare",
        "ur": "Ultra Rare", "cr": "Collector's Rare", "psr": "Prismatic Secret Rare", "gmr": "Ghost Rare"},
}
_PARENS = re.compile(r"\s*\(([^()]*)\)")


def _known(game_id: str) -> dict:
    return _COMMON | _BY_GAME.get(game_id, {})


def split_name(game_id: str, name: str) -> tuple[str, list[str]]:
    """«Kai'Sa (Alternate Art) (Foil)» → («Kai'Sa», ["Alternate Art"]). Unknown parentheses stay in the name."""
    known = _known(game_id)
    labels: list[str] = []

    def keep(m: re.Match) -> str:
        word = m.group(1).strip().lower()
        if word in known:
            label = known[word]
            if label and label not in labels:
                labels.append(label)
            return ""
        return m.group(0)

    base = re.sub(r"\s{2,}", " ", _PARENS.sub(keep, name)).strip()
    return base or name, labels


# --- MTG (Scryfall) ----------------------------------------------------------------------------------------

_FRAME_EFFECTS = {"showcase": "Showcase", "extendedart": "Extended Art", "inverted": None,   # text colour on borderless art: noise for customers
                  "shatteredglass": "Shattered Glass", "etched": None}
_PROMO_TYPES = {"textured": "Textured Foil", "serialized": "Serialized", "galaxyfoil": "Galaxy Foil",
                "surgefoil": "Surge Foil", "halofoil": "Halo Foil", "confettifoil": "Confetti Foil",
                "doublerainbow": "Double Rainbow", "oilslick": "Oil Slick", "stepandcompleat": "Step-and-Compleat",
                "gilded": "Gilded", "neonink": "Neon Ink", "raisedfoil": "Raised Foil", "ripplefoil": "Ripple Foil",
                "fracturefoil": "Fracture Foil", "prerelease": "Prerelease", "promopack": "Promo Pack",
                "datestamped": "Prerelease"}


def scryfall_treatment(c: dict) -> list[str]:
    labels: list[str] = []

    def add(label):
        if label and label not in labels:
            labels.append(label)

    for fx in c.get("frame_effects") or ():
        add(_FRAME_EFFECTS.get(fx))
    if c.get("border_color") == "borderless":
        add("Borderless")
    if c.get("full_art") and "Land" not in (c.get("type_line") or ""):
        add("Full Art")
    if c.get("lang") == "ph":
        add("Phyrexian")
    for p in c.get("promo_types") or ():
        add(_PROMO_TYPES.get(p))
    return labels


# --- shared ------------------------------------------------------------------------------------------------

def tag(label: str) -> str:
    return norm(label).replace(" ", "_")


def norm(text: str) -> str:
    """Lower case, no accents, letters and digits only, single spaces."""
    s = unicodedata.normalize("NFKD", text or "").encode("ascii", "ignore").decode().lower()
    return re.sub(r"[^a-z0-9]+", " ", s).strip()


def _pokemon_fingerprint(meta: dict) -> str:
    ext = meta.get("ext") or {}
    parts = [ext.get("HP", "")] + [ext[k] for k in sorted(ext) if k.startswith("Attack")] + [meta.get("rules_text", "")]
    text = norm(re.sub(r"<[^>]+>", " ", " ".join(str(p) for p in parts)))
    return hashlib.sha1(text.encode()).hexdigest()[:8]


def identity(game_id: str, name: str, meta: dict | str | None, oracle_id: str | None = None,
             scryfall: dict | None = None) -> dict:
    """Card columns for treatment and print group: {treatment, treatment_tags, print_group}."""
    if isinstance(meta, str):
        meta = json.loads(meta) if meta else {}
    meta = meta or {}
    if game_id == "mtg":
        labels = scryfall_treatment(scryfall) if scryfall is not None else []
        group = f"mtg:{oracle_id}" if oracle_id else f"mtg:{norm(name)}"
    else:
        base, labels = split_name(game_id, name)
        group = f"{game_id}:{norm(base)}"
        if game_id == "pokemon":
            group += f":{_pokemon_fingerprint(meta)}"
    return {"treatment": " · ".join(labels) or None,
            "treatment_tags": json.dumps([tag(x) for x in labels]) if labels else None,
            "print_group": group}


async def refresh(db, game_ids: list[str] | None = None, batch: int = 2000) -> dict:
    """Recompute treatment and print group from what is stored (name, metadata); no network. MTG is left to the
    Scryfall sync, which has the oracle ids. Returns {game: cards changed}. Caller commits."""
    from sqlalchemy import select, text

    from app.models.card import Card
    q = select(Card.id, Card.game_id, Card.name_en, Card.metadata_, Card.treatment, Card.treatment_tags,
               Card.print_group).where(Card.game_id != "mtg")
    if game_ids:
        q = q.where(Card.game_id.in_(game_ids))
    changed: dict[str, int] = {}
    rows: list[dict] = []
    upd = text("UPDATE card SET treatment = :treatment, treatment_tags = :treatment_tags, "
               "print_group = :print_group WHERE id = :id")
    for cid, game, name, meta, t, tt, g in (await db.execute(q)).all():
        look = identity(game, name, meta)
        if (t, tt, g) != (look["treatment"], look["treatment_tags"], look["print_group"]):
            rows.append({"id": cid, **look})
            changed[game] = changed.get(game, 0) + 1
            if len(rows) >= batch:
                await db.execute(upd, rows)
                rows = []
    if rows:
        await db.execute(upd, rows)
    return changed


async def coverage(db) -> dict:
    """Per game: cards, cards with a treatment, groups with more than one printing (for the task notes)."""
    from sqlalchemy import text
    out = {}
    for game, cards, treated in (await db.execute(text(
            "SELECT game_id, COUNT(*), SUM(treatment IS NOT NULL) FROM card GROUP BY game_id"))).all():
        multi = (await db.execute(text(
            "SELECT COUNT(*) FROM (SELECT 1 FROM card WHERE game_id = :g AND print_group IS NOT NULL "
            "GROUP BY print_group HAVING COUNT(*) > 1)"), {"g": game})).scalar()
        out[game] = {"cards": cards, "with_treatment": treated or 0, "groups_with_reprints": multi}
    return out
