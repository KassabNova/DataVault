"""Swiss tournament engine (E3 R4–R6). Pure functions, no database.

Players are ints (tournament_player ids). A match is (a, b, result) where b is
None for a bye and result is (a_games, b_games, drawn_games), or the strings
"draw" (match draw, 0–0–3) and "double_loss". Exact Fractions everywhere so
ties are real ties, broken last by player id.

Standings follow the MTR/DCI method: match points 3/1/0, MWP and GWP floored
at 1/3, OMW and OGW are the mean of opponents' MWP/GWP; byes count as a 2–0
win for the player but are left out of opponent averages.
"""
from __future__ import annotations

import random
from dataclasses import dataclass, field
from fractions import Fraction

FLOOR = Fraction(1, 3)
POKEMON_FLOOR = Fraction(1, 4)
DFS_LIMIT = 200_000


@dataclass(frozen=True)
class Match:
    a: int
    b: int | None
    result: tuple[int, int, int] | str  # (a_games, b_games, draws) | "draw" | "double_loss"


@dataclass
class Record:
    player: int
    mp: int = 0
    wins: int = 0
    losses: int = 0
    draws: int = 0
    rounds: int = 0
    game_points: int = 0
    games: int = 0
    opponents: list[int] = field(default_factory=list)
    byes: int = 0
    mwp: Fraction = FLOOR
    gwp: Fraction = FLOOR
    omw: Fraction = Fraction(0)
    ogw: Fraction = Fraction(0)
    oomw: Fraction = Fraction(0)
    rank: int = 0


def _apply(rec: Record, mine: int, theirs: int, draws: int, outcome: str) -> None:
    rec.rounds += 1
    rec.game_points += 3 * mine + draws
    rec.games += mine + theirs + draws
    if outcome == "win":
        rec.mp, rec.wins = rec.mp + 3, rec.wins + 1
    elif outcome == "draw":
        rec.mp, rec.draws = rec.mp + 1, rec.draws + 1
    else:
        rec.losses += 1


def standings(players: list[int], matches: list[Match], profile: str = "mtr") -> list[Record]:
    recs = {p: Record(p) for p in players}
    for m in matches:
        for p in (m.a, m.b):
            if p is not None and p not in recs:
                recs[p] = Record(p)  # dropped or removed players still count as opponents
        a = recs[m.a]
        if m.b is None:
            a.byes += 1
            _apply(a, 2, 0, 0, "win")
            continue
        b = recs[m.b]
        a.opponents.append(m.b)
        b.opponents.append(m.a)
        if m.result == "double_loss":
            _apply(a, 0, 0, 0, "loss")
            _apply(b, 0, 0, 0, "loss")
            continue
        ga, gb, gd = (0, 0, 3) if m.result == "draw" else m.result
        oa = "win" if ga > gb else "loss" if ga < gb else "draw"
        ob = {"win": "loss", "loss": "win", "draw": "draw"}[oa]
        _apply(a, ga, gb, gd, oa)
        _apply(b, gb, ga, gd, ob)
    floor = POKEMON_FLOOR if profile == "pokemon" else FLOOR
    for r in recs.values():
        r.mwp = max(Fraction(r.mp, 3 * r.rounds), floor) if r.rounds else floor
        r.gwp = max(Fraction(r.game_points, 3 * r.games), FLOOR) if r.games else FLOOR
    for r in recs.values():
        if r.opponents:
            r.omw = sum((recs[o].mwp for o in r.opponents), Fraction(0)) / len(r.opponents)
            r.ogw = sum((recs[o].gwp for o in r.opponents), Fraction(0)) / len(r.opponents)
    for r in recs.values():
        if r.opponents:
            r.oomw = sum((recs[o].omw for o in r.opponents), Fraction(0)) / len(r.opponents)
    key = (lambda r: (-r.mp, -r.omw, -r.oomw, r.player)) if profile == "pokemon" else \
        (lambda r: (-r.mp, -r.omw, -r.gwp, -r.ogw, r.player))
    out = sorted((recs[p] for p in players), key=key)
    for i, r in enumerate(out, 1):
        r.rank = i
    return out


def suggested_rounds(n: int) -> int:
    for limit, rounds in ((4, 2), (8, 3), (16, 4), (32, 5), (64, 6), (128, 7), (226, 8)):
        if n <= limit:
            return rounds
    return 9


@dataclass
class Pairing:
    tables: list[tuple[int, int]]   # in table order (table 1 first)
    bye: int | None
    rematches: int


def _dfs(order: list[int], played: set[frozenset], allow: int) -> tuple[list[tuple[int, int]], int] | None:
    steps = 0

    def go(rest: list[int], pairs: list, repeats: int) -> tuple[list, int] | None:
        nonlocal steps
        steps += 1
        if steps > DFS_LIMIT:
            raise TimeoutError
        if not rest:
            return pairs, repeats
        top, others = rest[0], rest[1:]
        for i, opp in enumerate(others):
            again = frozenset((top, opp)) in played
            if again and repeats + 1 > allow:
                continue
            found = go(others[:i] + others[i + 1:], pairs + [(top, opp)], repeats + again)
            if found:
                return found
        return None
    return go(order, [], 0)


def pair_round(ranked: list[int], played: set[frozenset], byes: dict[int, int], round_no: int,
               seed: int | None = None) -> Pairing:
    """`ranked`: active players in standings order (ignored for round 1, which
    shuffles with `seed`). `played`: frozenset pairs already played. `byes`:
    player -> byes received."""
    order = list(ranked)
    if round_no == 1:
        random.Random(seed).shuffle(order)
    bye = None
    if len(order) % 2:
        fewest = min(byes.get(p, 0) for p in order)
        bye = next(p for p in reversed(order) if byes.get(p, 0) == fewest)  # lowest ranked without (another) bye
        order.remove(bye)
    for allow in range(0, len(order) // 2 + 1):
        try:
            found = _dfs(order, played, allow)
        except TimeoutError:
            found = None
        if found:
            pairs, repeats = found
            return Pairing(pairs, bye, repeats)
    return Pairing([(order[i], order[i + 1]) for i in range(0, len(order), 2)], bye, -1)  # pragma: no cover


# ---- brackets (R6) -------------------------------------------------------------

def seed_order(n: int) -> list[int]:
    """Standard bracket order of seeds 1..n (n a power of two): 8 → 1,8,4,5,2,7,3,6."""
    order = [1, 2]
    while len(order) < n:
        size = len(order) * 2
        order = [x for s in order for x in (s, size + 1 - s)]
    return order


def bracket_round1(seeded: list[int]) -> list[tuple[int, int | None]]:
    """First-round matches for players in seed order; missing seeds are byes for the top seeds."""
    size = 1
    while size < len(seeded):
        size *= 2
    slots = seed_order(size)
    pl = {i + 1: p for i, p in enumerate(seeded)}
    return [(pl[slots[i]], pl.get(slots[i + 1])) for i in range(0, size, 2)]


def final_places(swiss_order: list[int], bracket_rounds: list[list[tuple[int, int]]]) -> list[int]:
    """`bracket_rounds`: per round, (winner, loser) pairs. Champion first, then
    finalist, then losers of each earlier round ordered by Swiss standing,
    then everyone else by Swiss standing."""
    rank = {p: i for i, p in enumerate(swiss_order)}
    if not bracket_rounds:
        return list(swiss_order)
    final = bracket_rounds[-1]
    out = [final[0][0], final[0][1]]
    for rnd in reversed(bracket_rounds[:-1]):
        out += sorted((loser for _, loser in rnd), key=rank.get)
    seen = set(out)
    return out + [p for p in swiss_order if p not in seen]


def split_prize(total_cents: int, pcts: list[int]) -> list[int]:
    """Split a pool by percentages (summing to 100) so shares add up exactly."""
    from app.pos.tax import spread
    return spread(total_cents, pcts)
