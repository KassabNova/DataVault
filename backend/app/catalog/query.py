"""E13 R2c: Scryfall-style search (https://scryfall.com/docs/syntax), the supported subset, compiled to SQL.

    q := or ;  or := and ("or" and)* ;  and := unary+ ;  unary := "-"? atom ;  atom := "(" or ")" | term
    term := word | "phrase" | !"exact name" | key op value      op ∈ : = != > < >= <=

`compile_query(text, game_id)` → (SQLAlchemy condition or None, unknown terms). Conditions use `Card` columns and,
for the store extras (is:foil, cond:, price, lang:), `Sku` columns — the caller's query must join `Sku`.
Unknown keywords are ignored and returned so the page can say «no entendimos: …»."""
from __future__ import annotations

import re
from dataclasses import dataclass

from sqlalchemy import Float, and_, cast, false, func, literal, not_, or_, select, true

from app.models.card import Card
from app.models.game import CardSet
from app.models.sku import Sku
from app.services.skus import FOIL_FINISHES

OPS = (">=", "<=", "!=", ":", "=", ">", "<")
TERM_RE = re.compile(r'^([a-zA-Z_]+)(>=|<=|!=|:|=|>|<)(.*)$')

MTG_COLORS = {"white": "W", "blue": "U", "black": "B", "red": "R", "green": "G"}
NICKNAMES = {
    # guilds
    "azorius": "WU", "dimir": "UB", "rakdos": "BR", "gruul": "RG", "selesnya": "GW", "orzhov": "WB", "izzet": "UR",
    "golgari": "BG", "boros": "RW", "simic": "GU",
    # shards and wedges
    "bant": "GWU", "esper": "WUB", "grixis": "UBR", "jund": "BRG", "naya": "RGW",
    "abzan": "WBG", "jeskai": "URW", "sultai": "BGU", "mardu": "RWB", "temur": "GUR",
    # colleges
    "silverquill": "WB", "prismari": "UR", "witherbloom": "BG", "lorehold": "RW", "quandrix": "GU",
    # four colors
    "chaos": "UBRG", "aggression": "BRGW", "altruism": "RGWU", "growth": "GWUB", "artifice": "WUBR",
}
RARITY_ORDER = {"common": 0, "uncommon": 1, "rare": 2, "special": 3, "mythic": 4, "bonus": 5}
TREATMENTS = {"showcase": "showcase", "borderless": "borderless", "extendedart": "extended_art", "extended": "extended_art",
              "fullart": "full_art", "serialized": "serialized", "textured": "textured_foil", "alternateart": "alternate_art",
              "altart": "alternate_art", "enchanted": "enchanted", "hyperspace": "hyperspace", "prestige": "prestige"}
LAYOUTS = {"dfc": ("transform", "modal_dfc", "double_faced_token", "reversible_card", "meld"), "mdfc": ("modal_dfc",),
           "transform": ("transform",), "tdfc": ("transform",), "split": ("split",), "flip": ("flip",), "meld": ("meld",),
           "adventure": ("adventure",), "leveler": ("leveler",)}
STAT_KEYS = {"pow": "power", "power": "power", "tou": "toughness", "toughness": "toughness", "loy": "loyalty", "loyalty": "loyalty"}


@dataclass
class Term:
    key: str | None
    op: str | None
    value: str
    exact: bool = False


# --- tokens and parse tree --------------------------------------------------------------------------------

def tokenize(q: str) -> list:
    out, i, n = [], 0, len(q)
    while i < n:
        ch = q[i]
        if ch.isspace():
            i += 1
        elif ch in "()":
            out.append(ch)
            i += 1
        else:
            neg = False
            if ch == "-" and i + 1 < n and not q[i + 1].isspace():
                neg = True
                i += 1
            j, buf, quoted = i, "", False
            while j < n and not q[j].isspace() and q[j] not in "()":
                if q[j] == '"':
                    k = q.find('"', j + 1)
                    k = n if k == -1 else k
                    buf += q[j + 1:k]
                    quoted = True
                    j = k + 1
                else:
                    buf += q[j]
                    j += 1
            if neg:
                out.append("-")
            out.append(("word", buf, quoted, q[i:j]))
            i = j
    return out


def parse(q: str):
    toks = tokenize(q or "")
    pos = 0

    def peek():
        return toks[pos] if pos < len(toks) else None

    def p_or():
        nonlocal pos
        parts = [p_and()]
        while isinstance(peek(), tuple) and peek()[1].lower() == "or" and not peek()[2]:
            pos += 1
            parts.append(p_and())
        parts = [p for p in parts if p is not None]
        return None if not parts else parts[0] if len(parts) == 1 else ("or", parts)

    def p_and():
        nonlocal pos
        parts = []
        while (t := peek()) is not None and t != ")" and not (isinstance(t, tuple) and t[1].lower() == "or" and not t[2]):
            u = p_unary()
            if u is not None:
                parts.append(u)
        return None if not parts else parts[0] if len(parts) == 1 else ("and", parts)

    def p_unary():
        nonlocal pos
        if peek() == "-":
            pos += 1
            a = p_atom()
            return ("not", a) if a is not None else None
        return p_atom()

    def p_atom():
        nonlocal pos
        t = peek()
        pos += 1
        if t == "(":
            inner = p_or()
            if peek() == ")":
                pos += 1
            return inner
        if t == ")":
            return None
        _, buf, quoted, raw = t
        if raw.startswith('!"') or raw.startswith("!"):
            return ("term", Term(None, None, buf.lstrip("!"), exact=True))
        m = TERM_RE.match(buf) if not raw.startswith('"') else None
        if m:
            return ("term", Term(m.group(1).lower(), m.group(2), m.group(3)))
        return ("term", Term(None, None, buf))

    return p_or()


# --- compile ----------------------------------------------------------------------------------------------

def _meta(path: str):
    return func.json_extract(Card.metadata_, f"$.{path}")


def _num_cmp(col, op: str, v: float):
    return {":": col == v, "=": col == v, "!=": col != v, ">": col > v, "<": col < v, ">=": col >= v, "<=": col <= v}[op]


def _colors_of(value: str, game_id: str) -> list[str] | int | str | None:
    v = value.strip().lower()
    if game_id == "mtg":
        if v in ("c", "colorless"):
            return "colorless"
        if v in ("m", "multicolor"):
            return "multicolor"
        if v.isdigit():
            return int(v)
        if v in NICKNAMES:
            return list(NICKNAMES[v])
        if v in MTG_COLORS:
            return [MTG_COLORS[v]]
        if re.fullmatch(r"[wubrg]+", v):
            return sorted(set(v.upper()))
        return None
    if v in ("colorless", "c"):
        return "colorless"
    if v in ("multicolor", "m"):
        return "multicolor"
    if v.isdigit():
        return int(v)
    return [w for w in re.split(r"[,/]", value) if w] or None


def _color_cond(col, op: str, wanted, all_colors: list[str] | None):
    n = func.coalesce(func.json_array_length(col), 0)
    if wanted == "colorless":
        return n == 0 if op != "!=" else n > 0
    if wanted == "multicolor":
        return n >= 2 if op != "!=" else n < 2
    if isinstance(wanted, int):
        return _num_cmp(n, op, wanted)
    has = [col.like(f'%"{c}"%') for c in wanted]
    exact_len = n == len(wanted)
    if op in (":", ">="):
        return and_(*has)
    if op == ">":
        return and_(*has, n > len(wanted))
    if op == "=":
        return and_(*has, exact_len)
    if op == "!=":
        return not_(and_(*has, exact_len))
    # <= / <: no color outside the set (and fewer for <)
    others = [c for c in (all_colors or []) if c not in wanted]
    sub = and_(*[not_(col.like(f'%"{c}"%')) for c in others]) if others else true()
    return and_(sub, n < len(wanted)) if op == "<" else sub


def _mana_cond(value: str):
    syms = re.findall(r"\{[^}]+\}|\d+|[A-Za-z]", value.upper())
    syms = [s if s.startswith("{") else f"{{{s}}}" for s in syms]
    conds = []
    for sym in set(syms):
        need = syms.count(sym)
        count = (func.length(Card.mana_cost) - func.length(func.replace(Card.mana_cost, sym, ""))) / len(sym)
        conds.append(count >= need)
    return and_(*conds) if conds else None


def _term(t: Term, game_id: str, unknown: list):
    k, op, v = t.key, t.op, t.value
    if k is None:
        if not v:
            return None
        return func.lower(Card.name_en) == v.lower() if t.exact else Card.name_en.ilike(f"%{v}%")
    color_col = Card.colors if game_id not in ("mtg", "*") else func.coalesce(Card.colors, _meta("face_colors"))
    if k in ("c", "color", "colour"):
        w = _colors_of(v, game_id) if game_id != "*" else (_colors_of(v, "mtg") or _colors_of(v, "other"))
        if w is None:
            unknown.append(f"{k}{op}{v}")
            return None
        return _color_cond(color_col, op, w, list("WUBRG") if game_id in ("mtg", "*") else None)
    if k in ("id", "identity", "ci") and game_id in ("mtg", "*"):
        w = _colors_of(v, "mtg")
        if w is None:
            unknown.append(f"{k}{op}{v}")
            return None
        return _color_cond(_meta("color_identity"), op if op != ":" else "<=", w, list("WUBRG"))
    if k in ("t", "type"):
        line = func.coalesce(Card.card_type, "") + " " + func.coalesce(Card.subtypes, "")
        return line.ilike(f"%{v}%")
    if k in ("o", "oracle", "text"):
        text_col = func.coalesce(_meta("oracle_text"), _meta("rules_text"), "")
        if "~" in v:                                   # ~ = this card's name
            return text_col.ilike(func.replace(literal(f"%{v}%"), "~", Card.name_en))
        return text_col.ilike(f"%{v}%")
    if k in ("kw", "keyword") and game_id in ("mtg", "*"):
        return _meta("keywords").ilike(f'%"{v}"%')
    if k in ("mv", "cmc", "manavalue", "cost", "hp", "ps", "energy"):
        if v.lower() in ("even", "odd"):
            return (func.cast(Card.cost, Float) % 2) == (0 if v.lower() == "even" else 1)
        try:
            return _num_cmp(Card.cost, op, float(v))
        except ValueError:
            unknown.append(f"{k}{op}{v}")
            return None
    if k in ("m", "mana") and game_id in ("mtg", "*"):
        return _mana_cond(v)
    if k in STAT_KEYS and game_id in ("mtg", "*"):
        col = cast(_meta(STAT_KEYS[k]), Float)
        if v.lower() in STAT_KEYS:
            other = cast(_meta(STAT_KEYS[v.lower()]), Float)
            return _num_cmp(col, op, other)
        try:
            return _num_cmp(col, op, float(v))
        except ValueError:
            unknown.append(f"{k}{op}{v}")
            return None
    if k in ("r", "rarity"):
        low = func.lower(Card.rarity)
        if op in (":", "=") or v.lower() not in RARITY_ORDER:
            return low.like(f"{v.lower()}%") if op != "!=" else not_(low.like(f"{v.lower()}%"))
        level = RARITY_ORDER[v.lower()]
        names = [r for r, lv in RARITY_ORDER.items() if _num_cmp_py(lv, op, level)]
        return low.in_(names)
    if k in ("s", "e", "set", "edition"):
        return func.lower(Card.set_id) == f"{game_id}:{v.lower()}" if game_id != "*" else func.lower(Card.set_id).like(f"%:{v.lower()}")
    if k in ("cn", "number"):
        return func.lower(Card.collector_number) == v.lower()
    if k in ("f", "format", "legal") and game_id in ("mtg", "*"):
        return _meta("legal").like(f'%"{v.lower()}"%')
    if k == "is":
        w = v.lower()
        if w in LAYOUTS:
            return _meta("layout").in_(LAYOUTS[w])
        if w in ("foil", "nonfoil"):
            return Sku.finish.in_(FOIL_FINISHES) if w == "foil" else Sku.finish.not_in(FOIL_FINISHES)
        if w in TREATMENTS:
            return Card.treatment_tags.like(f'%"{TREATMENTS[w]}"%')
        unknown.append(f"is:{v}")
        return None
    if k == "year":
        try:
            y = int(v)
        except ValueError:
            unknown.append(f"{k}{op}{v}")
            return None
        yr = cast(func.substr(func.coalesce(CardSet.released_at, CardSet.published_on), 1, 4), Float)
        return Card.set_id.in_(select(CardSet.id).where(_num_cmp(yr, op, y)))
    if k in ("cond", "condition"):
        return Sku.condition == v.upper()
    if k in ("price", "precio"):
        try:
            return _num_cmp(Sku.shelf_price_cents, op, round(float(v) * 100))
        except ValueError:
            unknown.append(f"{k}{op}{v}")
            return None
    if k in ("lang", "language", "idioma"):
        return Sku.language == v.lower()
    if k == "stock":
        return None                                   # the shop lists only stock; E13 whole-set mode handles -stock
    unknown.append(f"{k}{op}{v}")
    return None


def _num_cmp_py(a, op, b) -> bool:
    return {":": a == b, "=": a == b, "!=": a != b, ">": a > b, "<": a < b, ">=": a >= b, "<=": a <= b}[op]


def compile_query(q: str, game_id: str | None) -> tuple:
    """(condition or None, unknown terms). `game_id` None = no game scope: game-specific keys act as for MTG
    only when they make sense; colors as plain words."""
    tree = parse(q)
    unknown: list[str] = []
    g = game_id or "*"

    def walk(node):
        if node is None:
            return None
        kind = node[0]
        if kind == "term":
            return _term(node[1], g, unknown)
        if kind == "not":
            inner = walk(node[1])
            return not_(inner) if inner is not None else None
        parts = [p for p in (walk(x) for x in node[1]) if p is not None]
        if not parts:
            return None
        return and_(*parts) if kind == "and" else or_(*parts)

    cond = walk(tree)
    return cond, unknown


def uses_sku(q: str) -> bool:
    return bool(re.search(r"(^|\s|\(|-)(is:(non)?foil|cond(ition)?[:=]|price|precio|lang(uage)?[:=]|idioma[:=])", q or "", re.I))


__all__ = ["compile_query", "parse", "tokenize", "uses_sku", "false"]
