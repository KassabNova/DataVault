"""E7 R1: image source registry.

After D13 every game except MTG takes its catalog from TCGCSV, so there are two sources (the design's per-game
publisher sources no longer exist):
- `scryfall`: MTG singles, primary; `png` (745×1040); both faces of double-faced cards.
- `tcgplayer`: `_in_1000x1000` (largest TCGplayer serves). Primary for every other game's singles and for all
  sealed products; secondary copy of MTG singles (setting `image_mirror_secondary`).
Adding a source = one entry here."""
from __future__ import annotations

import json
from dataclasses import dataclass

FACES_BACK_LAYOUTS = {"transform", "modal_dfc", "double_faced_token", "reversible_card"}


@dataclass(frozen=True)
class ImageSource:
    name: str
    host: str
    rate_setting: str
    max_concurrency: int = 4


SOURCES = {
    "scryfall": ImageSource("scryfall", "cards.scryfall.io", "image_mirror_rate_scryfall"),
    "tcgplayer": ImageSource("tcgplayer", "tcgplayer-cdn.tcgplayer.com", "image_mirror_rate_tcgplayer"),
}


def scryfall_urls(external_ids: str | None, metadata: str | None) -> list[tuple[str, str]]:
    """[(face, url)] for an MTG card; none without a Scryfall id."""
    try:
        sid = (json.loads(external_ids) if external_ids else {}).get("scryfall")
    except ValueError:
        sid = None
    if not sid or len(sid) < 2:
        return []
    try:
        layout = (json.loads(metadata) if metadata else {}).get("layout")
    except ValueError:
        layout = None
    faces = ["front", "back"] if layout in FACES_BACK_LAYOUTS else ["front"]
    return [(f, f"https://cards.scryfall.io/png/{f}/{sid[0]}/{sid[1]}/{sid}.png") for f in faces]


def tcgplayer_url(product_id: int | None) -> str | None:
    return f"https://tcgplayer-cdn.tcgplayer.com/product/{int(product_id)}_in_1000x1000.jpg" if product_id else None


def card_assets(game_id: str, card_id: str, tcgplayer_id: int | None, external_ids: str | None, metadata: str | None,
                secondary: bool) -> list[dict]:
    """The assets a card should have: [{face, source, role, url}]."""
    out = []
    if game_id == "mtg":
        out += [{"face": f, "source": "scryfall", "role": "primary", "url": u} for f, u in scryfall_urls(external_ids, metadata)]
        if secondary and (u := tcgplayer_url(tcgplayer_id)):
            out.append({"face": "front", "source": "tcgplayer", "role": "secondary", "url": u})
    elif (u := tcgplayer_url(tcgplayer_id)):
        out.append({"face": "front", "source": "tcgplayer", "role": "primary", "url": u})
    return out
