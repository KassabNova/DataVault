"""E1 task 1: POS tax arithmetic. The same vectors are checked by the
TypeScript twin (frontend/tests/tax.test.ts)."""
import json
import random
from pathlib import Path

import pytest

from app.pos.tax import (LineInput, TaxError, compute_ticket, percent_of, round_price, shelf_from_net,
                         split_tax, spread, suggested_price)

VECTORS = json.loads((Path(__file__).parent / "fixtures" / "tax_vectors.json").read_text())


@pytest.mark.parametrize("v", VECTORS["shelf_from_net"])
def test_shelf_from_net(v):
    assert shelf_from_net(v["net"], v["rate_bp"]) == v["shelf"]


@pytest.mark.parametrize("v", VECTORS["split_tax"])
def test_split_tax(v):
    assert split_tax(v["total"], v["rate_bp"]) == (v["net"], v["tax"])


@pytest.mark.parametrize("v", VECTORS["spread"])
def test_spread(v):
    assert spread(v["amount"], v["weights"]) == v["shares"]


@pytest.mark.parametrize("v", VECTORS["tickets"], ids=lambda v: v["name"])
def test_tickets(v):
    r = compute_ticket([LineInput(**l) for l in v["lines"]], v["ticket_discount_cents"])
    e = v["expected"]
    assert (r.subtotal_cents, r.discount_cents, r.net_cents, r.tax_cents, r.total_cents) == (
        e["subtotal_cents"], e["discount_cents"], e["net_cents"], e["tax_cents"], e["total_cents"])
    assert [l.__dict__ for l in r.lines] == e["lines"]
    assert {str(k): v for k, v in r.tax_by_rate.items()} == e["tax_by_rate"]


@pytest.mark.parametrize("v", VECTORS["suggested"])
def test_suggested(v):
    s = suggested_price(v["market_usd_cents"], v["usd_to_mxn"], v["sell_multiplier"], v["rate_bp"],
                        v["rounding"], v["floor_cents"])
    assert s.__dict__ == v["expected"]


@pytest.mark.parametrize("v", VECTORS["errors"])
def test_invalid_tickets(v):
    with pytest.raises(TaxError):
        compute_ticket([LineInput(**l) for l in v["lines"]], v["ticket_discount_cents"])


def test_design_example():
    r = compute_ticket([LineInput(220000, 1, 1600), LineInput(2500, 1, 1600)])
    assert (r.total_cents, r.tax_cents) == (222500, 30690)


def test_customer_pays_the_shelf_price_and_parts_add_up():
    rng = random.Random(42)
    for _ in range(2000):
        lines = [LineInput(rng.randint(1, 500000), rng.randint(1, 5), rng.choice([0, 800, 1600]),
                           0) for _ in range(rng.randint(1, 6))]
        lines = [LineInput(l.unit_shelf_cents, l.quantity, l.rate_bp,
                           rng.randint(0, l.unit_shelf_cents * l.quantity // 3)) for l in lines]
        after = sum(l.unit_shelf_cents * l.quantity - l.line_discount_cents for l in lines)
        disc = rng.randint(0, after)
        r = compute_ticket(lines, disc)
        assert r.total_cents == r.subtotal_cents - r.discount_cents == after - disc
        assert r.net_cents + r.tax_cents == r.total_cents
        assert all(l.net_cents + l.tax_cents == l.total_cents and l.total_cents >= 0 for l in r.lines)
        assert sum(l.ticket_discount_cents for l in r.lines) == disc


def test_spread_is_proportional_within_one_cent():
    rng = random.Random(7)
    for _ in range(2000):
        w = [rng.randint(0, 10000) for _ in range(rng.randint(1, 8))]
        if sum(w) == 0:
            continue
        amount = rng.randint(0, 100000)
        shares = spread(amount, w)
        assert sum(shares) == amount
        assert all(abs(s - amount * wi / sum(w)) < 1 for s, wi in zip(shares, w))


def test_why_shelf_price_is_stored_not_net():
    """Some shelf prices have no whole-cent pre-tax price at 16 %; storing the
    shelf price avoids a $100.00 label turning into $99.99."""
    unreachable = [s for s in range(1, 10001) if shelf_from_net(split_tax(s, 1600)[0], 1600) != s]
    assert unreachable  # e.g. 4 cents
    assert shelf_from_net(split_tax(10000, 1600)[0], 1600) == 10000


@pytest.mark.parametrize("cents, rule, out", [
    (34995, "up_5", 35000), (35000, "up_5", 35000), (35001, "up_10", 36000),
    (34749, "nearest_5", 34500), (34750, "nearest_5", 35000), (1234, "none", 1234), (1, "up_1", 100),
])
def test_round_price(cents, rule, out):
    assert round_price(cents, rule) == out


def test_percent_and_floor():
    assert percent_of(4500, 1000) == 450
    assert suggested_price(1, "17.5", "1", 1600, "none", 500).shelf_cents == 500
    with pytest.raises(TaxError):
        round_price(100, "bogus")
