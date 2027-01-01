"""SKU codes you can read (owner, 2027-01-01): a 2-letter category prefix, the game for cards, and a counter per prefix
of at least 6 digits that keeps growing (CA-MTG-000123 … CA-MTG-1000000). Codes never change once given (labels).
Existing SKUs were recoded once by migration ff12c3d4e500 (nothing was labeled yet)."""
from __future__ import annotations

from sqlalchemy import text

CATEGORY = {"single": "CA", "sealed": "SE", "board_game": "JM", "accessory": "AC", "hobby": "HO", "printed_3d": "TA",
            "drink": "BE", "snack": "SN", "food": "CO", "service": "SV", "event": "EV"}
GAME = {"mtg": "MTG", "riftbound": "RB", "pokemon": "PKM", "onepiece": "OP", "lorcana": "LOR", "yugioh": "YGO",
        "swu": "SWU", "fab": "FAB"}
DIGITS = 6


def prefix(category_id: str | None, game_id: str | None) -> str:
    cat = CATEGORY.get(category_id or "", "OT")
    if cat == "CA" or (cat == "SE" and game_id):          # cards and sealed carry the game (owner 2027-01-01)
        g = GAME.get(game_id or "") or (game_id or "X")[:3].upper()
        return f"{cat}-{g}"
    return cat


async def next_code(db, category_id: str | None, game_id: str | None) -> str:
    """Take the next number for this prefix (one counter row per prefix). Caller commits."""
    p = prefix(category_id, game_id)
    await db.execute(text("INSERT INTO sku_code_counter (prefix, last) VALUES (:p, 0) ON CONFLICT(prefix) DO NOTHING"), {"p": p})
    n = (await db.execute(text("UPDATE sku_code_counter SET last = last + 1 WHERE prefix = :p RETURNING last"), {"p": p})).scalar_one()
    return f"{p}-{n:0{DIGITS}d}"
