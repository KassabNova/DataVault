"""Juegos de mesa catalog: the filter groups of elduende.com.mx/shop (Solo en stock, Idioma, Jugadores,
Duración, Nivel, Edad, Precio, Tipo de juego, Oferta, Mecánica, Temática, Editorial) and its
"¿Cómo quieres jugar?" occasions. Filtering and facet counts run in Python: a store has hundreds
of board games, not millions."""
from __future__ import annotations

import json

LANGUAGES = {"es": "Español", "en": "Inglés", "es_en": "Español e inglés", "multi": "Multilenguaje"}
LEVELS = {"ligero": "Ligero", "medio": "Medio", "pesado": "Pesado", "exigente": "Exigente"}
GAME_TYPES = {"base": "Juego base", "expansion": "Expansión", "edicion_especial": "Edición especial"}
MECHANICS = ["Cooperativo", "Colocación de trabajadores", "Construcción de mazos", "Draft", "Control de área",
             "Gestión de recursos", "Colocación de losetas", "Deducción", "Faroleo", "Tirada de dados",
             "Roles ocultos", "Legacy", "Arriesgar (push your luck)", "Subastas", "Colección de sets",
             "Escritura (roll & write)", "Narrativo", "Destreza", "Tiempo real", "Equipos"]
THEMES = ["Fantasía", "Ciencia ficción", "Historia", "Naturaleza y animales", "Terror", "Misterio", "Economía",
          "Guerra", "Humor", "Abstracto", "Viajes y exploración", "Comida", "Mitología", "Piratas", "Deportes"]
OCCASIONS = {"en-espanol": "En español", "para-dos": "Para dos", "cooperativos": "Cooperativos",
             "para-fiestas": "Para fiestas", "familiares": "Familiares", "para-adultos": "Para adultos",
             "baratos": "Baratos", "estrategicos": "Estratégicos"}
TAGGED_OCCASIONS = ("para-fiestas", "familiares", "para-adultos")   # set by hand; the rest are derived
PLAYERS = {"1": "1 (solitario)", "2": "2", "3": "3", "4": "4", "5": "5", "6": "6 o más"}
DURATIONS = {"0-30": "Hasta 30 min", "30-60": "30 a 60 min", "60-120": "1 a 2 horas", "120-": "Más de 2 horas"}
AGES = {"6": "Desde 6 años", "8": "Desde 8", "10": "Desde 10", "12": "Desde 12", "14": "Desde 14", "18": "Adultos (18+)"}
PRICES = {"0-50000": "Hasta $500", "50000-100000": "$500 a $1,000", "100000-200000": "$1,000 a $2,000", "200000-": "Más de $2,000"}
CHEAP_CENTS = 60000


def options() -> dict:
    return {"idioma": LANGUAGES, "jugadores": PLAYERS, "duracion": DURATIONS, "nivel": LEVELS, "edad": AGES, "precio": PRICES,
            "tipo": GAME_TYPES, "oferta": {"si": "En oferta"}, "mecanica": {m: m for m in MECHANICS},
            "tematica": {t: t for t in THEMES}, "ocasion": OCCASIONS, "ocasion_manual": {k: OCCASIONS[k] for k in TAGGED_OCCASIONS}}


def _rng(key: str) -> tuple[int, int | None]:
    a, b = key.split("-")
    return int(a), (int(b) if b else None)


def info_dict(i) -> dict:
    if i is None:
        return {"language": None, "min_players": None, "max_players": None, "min_minutes": None, "max_minutes": None, "level": None,
                "min_age": None, "game_type": None, "mechanics": [], "themes": [], "occasions": [], "publisher": None, "compare_at_cents": None}
    return {"language": i.language, "min_players": i.min_players, "max_players": i.max_players, "min_minutes": i.min_minutes,
            "max_minutes": i.max_minutes, "level": i.level, "min_age": i.min_age, "game_type": i.game_type,
            "mechanics": json.loads(i.mechanics or "[]"), "themes": json.loads(i.themes or "[]"),
            "occasions": json.loads(i.occasions or "[]"), "publisher": i.publisher, "compare_at_cents": i.compare_at_cents}


def facts(item: dict) -> dict[str, set[str]]:
    """Every filter value an item matches, per group. `item` = product dict + `info` + `price_cents` + `available`."""
    d, price = item["info"], item["price_cents"] or 0
    f: dict[str, set[str]] = {k: set() for k in ("stock", "idioma", "jugadores", "duracion", "nivel", "edad", "precio", "tipo",
                                                   "oferta", "mecanica", "tematica", "editorial", "ocasion")}
    if item["available"] > 0:
        f["stock"].add("si")
    if d["language"]:
        f["idioma"].add(d["language"])
    lo, hi = d["min_players"], d["max_players"] or d["min_players"]
    if lo:
        for n in range(1, 7):
            if lo <= n <= hi or (n == 6 and hi >= 6):
                f["jugadores"].add(str(n))
    m_lo, m_hi = d["min_minutes"], d["max_minutes"] or d["min_minutes"]
    if m_lo:
        for key in DURATIONS:
            a, b = _rng(key)
            if m_lo < (b if b is not None else 10**6) and m_hi > a or (m_lo == m_hi and a <= m_lo <= (b or 10**6)):
                f["duracion"].add(key)
    if d["level"]:
        f["nivel"].add(d["level"])
    if d["min_age"] is not None:
        f["edad"].update(k for k in AGES if d["min_age"] <= int(k))   # "desde 10": games playable by a 10-year-old
    for key in PRICES:
        a, b = _rng(key)
        if a <= price and (b is None or price < b):
            f["precio"].add(key)
    if d["game_type"]:
        f["tipo"].add(d["game_type"])
    if d["compare_at_cents"] and d["compare_at_cents"] > price:
        f["oferta"].add("si")
    f["mecanica"].update(d["mechanics"])
    f["tematica"].update(d["themes"])
    if d["publisher"]:
        f["editorial"].add(d["publisher"])
    occ = set(o for o in d["occasions"] if o in TAGGED_OCCASIONS)
    if d["language"] in ("es", "es_en", "multi"):
        occ.add("en-espanol")
    if lo and lo <= 2 <= hi:
        occ.add("para-dos")
    if "Cooperativo" in d["mechanics"]:
        occ.add("cooperativos")
    if price and price < CHEAP_CENTS:
        occ.add("baratos")
    if d["level"] in ("pesado", "exigente"):
        occ.add("estrategicos")
    if d["min_age"] and d["min_age"] >= 18:
        occ.add("para-adultos")
    f["ocasion"] = occ
    return f


GROUPS = ("stock", "ocasion", "idioma", "jugadores", "duracion", "nivel", "edad", "precio", "tipo", "oferta", "mecanica", "tematica", "editorial")
MULTI = ("mecanica", "tematica")   # all selected values must match (AND); other groups: any (OR)


def apply(items: list[dict], selected: dict[str, list[str]]) -> tuple[list[dict], dict[str, dict[str, int]]]:
    """Filter, and count each option as if it were added to the current selection (standard faceting)."""
    fs = [(it, facts(it)) for it in items]

    def ok(f, skip: str | None = None) -> bool:
        for g, vals in selected.items():
            if g == skip or not vals:
                continue
            have = f.get(g, set())
            if g in MULTI:
                if not set(vals) <= have:
                    return False
            elif not have & set(vals):
                return False
        return True

    shown = [it for it, f in fs if ok(f)]
    facets: dict[str, dict[str, int]] = {}
    for g in GROUPS:
        counts: dict[str, int] = {}
        for it, f in fs:
            if ok(f, skip=None if g in MULTI else g):
                for v in f.get(g, ()):
                    counts[v] = counts.get(v, 0) + 1
        facets[g] = counts
    return shown, facets
