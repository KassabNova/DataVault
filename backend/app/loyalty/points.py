"""Points arithmetic (E2 R5, R6). Integer cents; 1 point = 100 cents = $1 MXN.
TypeScript twin: frontend/src/services/points.ts. Both are tested against
tests/fixtures/points_vectors.json.

earn(): the part of a ticket paid with store credit earns nothing; it is
spread over the lines by line total. Each line earns its category rate on
the rest. Cash actually kept (cash payments minus change) earns an extra
cash bonus. The ticket total is capped.
"""
from __future__ import annotations

from dataclasses import dataclass

from app.pos.tax import percent_of, spread


class PointsError(ValueError):
    pass


@dataclass(frozen=True)
class Earned:
    lines: list[int]          # points cents per line (category rate)
    cash_bonus: int
    total: int                # after the cap


def earn(line_totals: list[int], rates_bp: list[int], credit_paid: int, cash_kept: int,
         cash_bonus_bp: int, cap_cents: int) -> Earned:
    if len(line_totals) != len(rates_bp):
        raise PointsError("one rate per line")
    ticket = sum(line_totals)
    if credit_paid < 0 or cash_kept < 0 or credit_paid > ticket:
        raise PointsError("payments don't fit the ticket")
    shares = spread(credit_paid, line_totals) if ticket else [0] * len(line_totals)
    per_line = [percent_of(t - s, r) for t, s, r in zip(line_totals, shares, rates_bp)]
    bonus = percent_of(min(cash_kept, ticket - credit_paid), cash_bonus_bp)
    return Earned(per_line, bonus, min(sum(per_line) + bonus, cap_cents))


def max_redeem(ticket_total: int, balance: int, step_points: int, max_pct: int) -> int:
    """Largest redemption (cents) allowed: a multiple of the step, at most
    max_pct % of the ticket, never more than a positive balance."""
    step = step_points * 100
    if step <= 0:
        raise PointsError("step must be positive")
    limit = min(ticket_total * max_pct // 100, max(balance, 0))
    return limit - limit % step


def check_redeem(amount: int, ticket_total: int, balance: int, step_points: int, max_pct: int) -> None:
    if amount < 0 or amount % (step_points * 100):
        raise PointsError(f"canjea en múltiplos de {step_points} puntos")
    if amount > max_redeem(ticket_total, balance, step_points, max_pct):
        raise PointsError(f"máximo {max_redeem(ticket_total, balance, step_points, max_pct) // 100} puntos en este ticket")


def reverse_fraction(earned_cents: int, returned_cents: int, line_total: int) -> int:
    """Points to take back when `returned_cents` of a line worth `line_total` is
    returned (rounded half-up, never more than was earned)."""
    if line_total <= 0:
        return 0
    return min(earned_cents, (2 * earned_cents * returned_cents + line_total) // (2 * line_total))


def display(points_cents: int) -> int:
    """Whole points shown to people: rounded toward zero."""
    return int(points_cents / 100)
