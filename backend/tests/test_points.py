"""E2 task 1: points arithmetic against the shared vectors."""
import json
from pathlib import Path

import pytest

from app.loyalty import points as p
from app.pos.tax import spread

V = json.loads((Path(__file__).parent / "fixtures" / "points_vectors.json").read_text())


@pytest.mark.parametrize("v", V["earn"], ids=lambda v: v["name"])
def test_earn(v):
    e = p.earn(v["line_totals"], v["rates_bp"], v["credit_paid"], v["cash_kept"], v["cash_bonus_bp"], v["cap_cents"])
    assert (e.lines, e.cash_bonus, e.total) == (v["lines"], v["cash_bonus"], v["total"])


def test_worked_example_from_shelf_prices():
    """The design's example starts from shelf prices and a $100 points discount."""
    after = [t - d for t, d in zip([220000, 2500], spread(10000, [220000, 2500]))]
    assert after == [210112, 2388]


@pytest.mark.parametrize("v", V["max_redeem"])
def test_max_redeem(v):
    assert p.max_redeem(v["ticket_total"], v["balance"], v["step_points"], v["max_pct"]) == v["result"]


@pytest.mark.parametrize("v", V["reverse_fraction"])
def test_reverse_fraction(v):
    assert p.reverse_fraction(v["earned"], v["returned"], v["line_total"]) == v["result"]


def test_redeem_checks():
    p.check_redeem(10000, 222500, 30000, 50, 50)
    with pytest.raises(p.PointsError, match="múltiplos"):
        p.check_redeem(2500, 222500, 30000, 50, 50)
    with pytest.raises(p.PointsError, match="máximo"):
        p.check_redeem(35000, 222500, 30000, 50, 50)
    with pytest.raises(p.PointsError):
        p.earn([100], [100], 200, 0, 0, 0)
    assert p.display(4538) == 45 and p.display(-150) == -1
