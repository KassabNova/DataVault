"""Readable card URLs: /carta/<game>/<set>/<number>-<name>[/<finish>], e.g. /carta/mtg/dmu/369-sheoldred-the-apocalypse/foil.

Card ids hold characters that need percent-encoding (`:`, `/`, `#`, `★`, spaces), so each card gets a stored
`slug` (unique) made only of a-z, 0-9 and hyphens; the rare collision gets `-2`, `-3`… The old `/carta?id=` links
keep working and are redirected to the slug."""
from __future__ import annotations

import re
import unicodedata

from sqlalchemy import text

SYMBOLS = {"★": " star ", "☆": " star ", "*": " star ", "†": " dagger ", "Φ": " phi ", "&": " and ", "+": " plus ",
           "!": " exclamation ", "?": " question "}


def part(value: str) -> str:
    s = "".join(SYMBOLS.get(ch, ch) for ch in value or "")
    s = unicodedata.normalize("NFKD", s).encode("ascii", "ignore").decode().lower()
    return re.sub(r"[^a-z0-9]+", "-", s).strip("-") or "x"


def base(card_id: str, game_id: str, set_id: str, number: str, name: str) -> str:
    from app.catalog.treatments import split_name
    set_code = set_id.split(":", 1)[1] if ":" in set_id else set_id
    shown = name if game_id == "mtg" else split_name(game_id, name)[0]
    return f"{part(game_id)}/{part(set_code)}/{part(number.split('#')[0])}-{part(shown)}"[:200]


FINISH_TO_URL = lambda f: (f or "normal").replace("_", "-")  # noqa: E731
URL_TO_FINISH = lambda s: (s or "").replace("-", "_")      # noqa: E731


async def fill(db, batch: int = 2000) -> int:
    """Give every card without one a unique slug. Caller commits."""
    taken = {s for (s,) in (await db.execute(text("SELECT slug FROM card WHERE slug IS NOT NULL"))).all()}
    rows = (await db.execute(text("SELECT id, game_id, set_id, collector_number, name_en FROM card WHERE slug IS NULL "
                                  "ORDER BY id"))).all()
    out = []
    for cid, game, set_id, number, name in rows:
        b = base(cid, game, set_id, number, name)
        s, n = b, 1
        while s in taken:
            n += 1
            s = f"{b}-{n}"
        taken.add(s)
        out.append({"id": cid, "slug": s})
    for i in range(0, len(out), batch):
        await db.execute(text("UPDATE card SET slug = :slug WHERE id = :id"), out[i:i + batch])
    return len(out)


def card_path(slug: str | None, card_id: str, finish: str | None = None) -> str:
    """The card page path, finish always included when given (without it the page opens the cheapest finish in
    stock); the old query form only for a card that has no slug yet."""
    from urllib.parse import urlencode
    if slug:
        return f"/carta/{slug}" + (f"/{FINISH_TO_URL(finish)}" if finish else "")
    return "/carta?" + urlencode({"id": card_id, **({"finish": finish} if finish else {})})


def split_path(rest: str) -> tuple[str, str | None]:
    """'mtg/dmu/369-sheoldred/foil' → ('mtg/dmu/369-sheoldred', 'foil')."""
    from app.services.skus import FINISHES
    rest = rest.strip("/")
    head, _, last = rest.rpartition("/")
    if head.count("/") >= 2 and URL_TO_FINISH(last) in FINISHES:
        return head, URL_TO_FINISH(last)
    return rest, None
