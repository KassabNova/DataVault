"""E3 task 1: Swiss engine."""
import itertools
import random
from fractions import Fraction

import pytest

from app.tournaments import swiss as s
from app.tournaments.swiss import Match


def test_hand_worked_standings():
    # 4 players, 2 rounds. R1: 1 beats 2 2-0, 3 beats 4 2-1. R2: 1 beats 3 2-1, 2 draws 4 1-1-1.
    ms = [Match(1, 2, (2, 0, 0)), Match(3, 4, (2, 1, 0)), Match(1, 3, (2, 1, 0)), Match(2, 4, (1, 1, 1))]
    st = {r.player: r for r in s.standings([1, 2, 3, 4], ms)}
    # 2 and 4 tie on 1 point; OMW breaks it: 2 met 1 (1.00) and 4 (0.33) = 0.67, 4 met 3 (0.50) and 2 (0.33) = 0.42
    assert [r.player for r in s.standings([1, 2, 3, 4], ms)] == [1, 3, 2, 4]
    assert st[2].omw == Fraction(2, 3) and st[4].omw == Fraction(5, 12)
    assert (st[1].mp, st[3].mp, st[2].mp, st[4].mp) == (6, 3, 1, 1)
    assert st[2].mwp == Fraction(1, 3)              # 1/6 floored to 1/3
    assert st[1].omw == (Fraction(1, 3) + Fraction(1, 2)) / 2
    # player 4: lost 1-2 (1 game won) then 1-1-1 (1 win, 1 draw): game points 3+3+1 = 7 over 6 games
    assert st[4].game_points == 7 and st[4].games == 6 and st[4].gwp == Fraction(7, 18)


def test_bye_counts_as_win_but_not_as_opponent():
    ms = [Match(1, None, "bye"), Match(2, 3, (2, 0, 0))]
    st = {r.player: r for r in s.standings([1, 2, 3], ms)}
    assert st[1].mp == 3 and st[1].opponents == [] and st[1].omw == 0
    assert st[2].omw == Fraction(1, 3)


def test_dropped_players_still_count_and_double_loss():
    st = {r.player: r for r in s.standings([1], [Match(1, 9, "double_loss")])}
    assert st[1].mp == 0 and st[1].opponents == [9]


def test_round1_is_seeded_and_reproducible():
    a = s.pair_round(list(range(1, 9)), set(), {}, 1, seed=42)
    b = s.pair_round(list(range(1, 9)), set(), {}, 1, seed=42)
    assert a.tables == b.tables and a.bye is None and len(a.tables) == 4


def test_bye_goes_to_lowest_without_bye():
    p = s.pair_round([1, 2, 3, 4, 5], set(), {5: 1}, 2)
    assert p.bye == 4
    p = s.pair_round([1, 2, 3], set(), {1: 1, 2: 1, 3: 1}, 4)
    assert p.bye == 3


def test_avoids_rematches_and_pairs_down_minimally():
    played = {frozenset((1, 2)), frozenset((3, 4))}
    p = s.pair_round([1, 2, 3, 4], played, {}, 2)
    assert p.rematches == 0 and set(map(frozenset, p.tables)) == {frozenset((1, 3)), frozenset((2, 4))}


def test_forced_rematch_only_when_unavoidable():
    played = {frozenset(x) for x in itertools.combinations([1, 2, 3, 4], 2)}
    p = s.pair_round([1, 2, 3, 4], played, {}, 4)
    assert p.rematches == 2


@pytest.mark.parametrize("n", [8, 9, 16, 33, 64])
def test_random_events_never_rematch_while_possible(n):
    rng = random.Random(n)
    players = list(range(1, n + 1))
    matches, played, byes = [], set(), {}
    for rnd in range(1, s.suggested_rounds(n) + 1):
        ranked = [r.player for r in s.standings(players, matches)]
        p = s.pair_round(ranked, played, byes, rnd, seed=7)
        assert p.rematches == 0, (n, rnd)
        seen = [x for t in p.tables for x in t] + ([p.bye] if p.bye else [])
        assert sorted(seen) == players
        if p.bye:
            byes[p.bye] = byes.get(p.bye, 0) + 1
            matches.append(Match(p.bye, None, "bye"))
        for a, b in p.tables:
            played.add(frozenset((a, b)))
            matches.append(Match(a, b, rng.choice([(2, 0, 0), (2, 1, 0), (0, 2, 0), (1, 2, 0), (1, 1, 1)])))
    assert max(byes.values(), default=0) <= 1


def test_adversarial_8_players_7_rounds():
    players = list(range(1, 9))
    played = set()
    for rnd in range(1, 8):
        p = s.pair_round(players, played, {}, rnd, seed=1)
        assert p.rematches == 0, rnd   # a round-robin of 8 exists, so 7 rematch-free rounds must be found
        played |= {frozenset(t) for t in p.tables}
    assert len(played) == 28


def test_suggested_rounds_table():
    assert [s.suggested_rounds(n) for n in (4, 5, 8, 9, 16, 17, 32, 33, 64, 65)] == [2, 3, 3, 4, 4, 5, 5, 6, 6, 7]


def test_brackets_places_and_prizes():
    assert s.seed_order(8) == [1, 8, 4, 5, 2, 7, 3, 6]
    assert s.bracket_round1([10, 20, 30, 40, 50, 60, 70, 80]) == [(10, 80), (40, 50), (20, 70), (30, 60)]
    assert s.bracket_round1([10, 20, 30]) == [(10, None), (20, 30)]
    swiss_order = [10, 20, 30, 40, 50, 60, 70, 80, 90]
    rounds = [[(10, 80), (50, 40), (20, 70), (30, 60)], [(10, 50), (30, 20)], [(30, 10)]]
    assert s.final_places(swiss_order, rounds) == [30, 10, 20, 50, 40, 60, 70, 80, 90]
    assert s.split_prize(100001, [50, 30, 20]) == [50001, 30000, 20000]
