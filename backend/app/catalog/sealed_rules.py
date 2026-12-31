"""Sealed product type rules per game (E4 R7.2). First match wins."""
from __future__ import annotations

import re

PRODUCT_TYPES = ("pack", "box", "case", "bundle", "deck", "event_kit", "other", "unclassified")

_RULES: dict[str, list[tuple[str, str]]] = {
    "riftbound": [
        (r"\bcase\b", "case"),
        (r"(champion deck|showdown decks?).*\bdisplay\b", "box"),
        (r"champion deck|showdown decks?", "deck"),
        (r"booster display|booster box", "box"),
        (r"art bundle", "bundle"),
        (r"booster pack|promo pack", "pack"),
        (r"pre-rift (event )?kit|event kit", "event_kit"),
        (r"vault bundle|bundle|box set|collection|gift of the rift|\bbox\b", "bundle"),
        (r"bulk runes", "other"),
    ],
}
_RULES["mtg"] = [
    (r"\bcase\b", "case"),
    (r"(play|draft|set|collector|jumpstart|commander|bundle).*booster (display|box)|booster (display|box)", "box"),
    (r"prerelease (pack|kit)", "event_kit"),
    (r"\bbundle\b|fat pack|gift (box|bundle)", "bundle"),
    (r"commander deck|starter (kit|deck)|challenger deck|planeswalker deck|\bdeck\b", "deck"),
    (r"booster pack|\bpack\b|sleeve", "pack"),
    (r"secret lair|collection|box set|anthology|from the vault|signature spellbook", "bundle"),
]
_DEFAULT = [
    (r"\bcase\b", "case"),
    (r"booster (display|box)|display\b", "box"),
    (r"booster pack|\bpack\b", "pack"),
    (r"\bdeck\b", "deck"),
    (r"pre-?release|event kit", "event_kit"),
    (r"bundle|collection|box set|tin\b", "bundle"),
]
_COMPILED = {g: [(re.compile(p, re.I), t) for p, t in rules] for g, rules in {**_RULES, "_default": _DEFAULT}.items()}


def classify(game_id: str, name: str) -> str:
    for pattern, kind in _COMPILED.get(game_id, _COMPILED["_default"]):
        if pattern.search(name):
            return kind
    return "unclassified"
