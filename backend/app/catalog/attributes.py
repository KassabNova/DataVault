"""E13 R2b: every game's color / cost / type, named the way its players say them.

`color`: values stored in card.colors (JSON list). `cost`: card.cost, filled from `source` (a TCGCSV ext column,
or Scryfall cmc for MTG); None = the game has no such number. `type`: card.card_type. Adding a game = one entry."""
from __future__ import annotations

import json

ATTRIBUTES: dict[str, dict] = {
    "mtg": {"color": {"es": "Color", "en": "Color",
                      "values": {"W": "Blanco", "U": "Azul", "B": "Negro", "R": "Rojo", "G": "Verde"}},
            "cost": {"es": "Valor de maná", "en": "Mana value", "source": "scryfall:cmc"},
            "type": {"es": "Tipo", "en": "Type"}},
    "riftbound": {"color": {"es": "Dominio", "en": "Domain"}, "cost": {"es": "Energía", "en": "Energy", "source": "energy_cost"},
                  "type": {"es": "Tipo", "en": "Type"}},
    "pokemon": {"color": {"es": "Tipo de energía", "en": "Energy type"}, "cost": {"es": "PS", "en": "HP", "source": "ext.HP"},
                "type": {"es": "Etapa o clase", "en": "Stage or kind"}},
    "lorcana": {"color": {"es": "Tinta", "en": "Ink"}, "cost": {"es": "Costo de tinta", "en": "Ink cost", "source": "ext.CostInk"},
                "type": {"es": "Tipo", "en": "Type"}},
    "onepiece": {"color": {"es": "Color", "en": "Color"}, "cost": {"es": "Costo", "en": "Cost", "source": "ext.Cost"},
                 "type": {"es": "Tipo", "en": "Type"}},
    "swu": {"color": {"es": "Aspecto", "en": "Aspect"}, "cost": {"es": "Costo", "en": "Cost", "source": "ext.Cost"},
            "type": {"es": "Tipo", "en": "Type"}},
    "yugioh": {"color": {"es": "Atributo", "en": "Attribute"}, "cost": None, "type": {"es": "Tipo", "en": "Type"}},
    "fab": {"color": {"es": "Color", "en": "Color"}, "cost": {"es": "Costo", "en": "Cost", "source": "ext.Cost"},
            "type": {"es": "Tipo", "en": "Type"}},
}


def for_game(game_id: str) -> dict:
    return ATTRIBUTES.get(game_id) or {"color": {"es": "Color", "en": "Color"}, "cost": None, "type": {"es": "Tipo", "en": "Type"}}


def _num(v) -> float | None:
    try:
        return float(str(v).strip().rstrip("+"))
    except (TypeError, ValueError):
        return None


def cost_from_metadata(game_id: str, metadata: str | dict | None) -> float | None:
    """A TCGCSV game's main number from card.metadata (MTG comes from Scryfall instead)."""
    a = for_game(game_id).get("cost")
    if not a or a["source"].startswith("scryfall"):
        return None
    meta = json.loads(metadata) if isinstance(metadata, str) else (metadata or {})
    src = a["source"]
    return _num((meta.get("ext") or {}).get(src[4:]) if src.startswith("ext.") else meta.get(src))


async def fill_costs(db, batch: int = 2000) -> int:
    """card.cost for TCGCSV games from what's stored. Caller commits."""
    from sqlalchemy import text
    rows = (await db.execute(text("SELECT id, game_id, metadata, cost FROM card WHERE game_id != 'mtg' AND metadata IS NOT NULL"))).all()
    out = [{"id": i, "c": c} for i, g, m, old in rows if (c := cost_from_metadata(g, m)) != old]
    for k in range(0, len(out), batch):
        await db.execute(text("UPDATE card SET cost = :c WHERE id = :id"), out[k:k + batch])
    return len(out)
