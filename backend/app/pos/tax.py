"""POS tax and price arithmetic (E1 R3, R4, R5.4). Integer cents only.

Rules (design.md, "Tax arithmetic"):
- Shelf price is what the customer pays per unit, tax included.
- `add` tax categories: shelf = round(net price × (1 + rate)).
- Line tax is always worked back from the line's tax-included total:
  net = round(total / (1 + rate)), tax = total − net. So net + tax = total
  exactly and the customer pays exactly the displayed price.
- A ticket discount is spread over lines in proportion to their totals
  after line discounts (largest-remainder method), so shares sum exactly.

frontend/src/services/tax.ts implements the same rules; both are tested
against backend/tests/fixtures/tax_vectors.json.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from decimal import ROUND_HALF_UP, Decimal

BP = 10_000  # basis points per 100 %


class TaxError(ValueError):
    pass


def _div_half_up(numerator: int, denominator: int) -> int:
    """Half-up integer division for non-negative numerator, positive denominator."""
    if numerator < 0 or denominator <= 0:
        raise TaxError("amounts must be non-negative")
    return (2 * numerator + denominator) // (2 * denominator)


def shelf_from_net(net_cents: int, rate_bp: int) -> int:
    """Tax-included shelf price from a pre-tax price (`add` categories)."""
    return _div_half_up(net_cents * (BP + rate_bp), BP)


def split_tax(total_cents: int, rate_bp: int) -> tuple[int, int]:
    """(net, tax) of a tax-included amount."""
    net = _div_half_up(total_cents * BP, BP + rate_bp)
    return net, total_cents - net


def percent_of(amount_cents: int, percent_bp: int) -> int:
    """`percent_bp` of an amount, half-up (1000 bp = 10 %)."""
    return _div_half_up(amount_cents * percent_bp, BP)


def spread(amount_cents: int, weights: list[int]) -> list[int]:
    """Split `amount_cents` in proportion to `weights` so shares sum exactly.
    Largest remainder; ties go to the earlier line."""
    if amount_cents < 0 or any(w < 0 for w in weights):
        raise TaxError("amounts must be non-negative")
    total = sum(weights)
    if amount_cents == 0:
        return [0] * len(weights)
    if total == 0:
        raise TaxError("nothing to spread the amount over")
    shares = [amount_cents * w // total for w in weights]
    remainders = [amount_cents * w % total for w in weights]
    left = amount_cents - sum(shares)
    for i in sorted(range(len(weights)), key=lambda i: (-remainders[i], i))[:left]:
        shares[i] += 1
    return shares


@dataclass(frozen=True)
class LineInput:
    unit_shelf_cents: int
    quantity: int
    rate_bp: int
    line_discount_cents: int = 0


@dataclass(frozen=True)
class LineResult:
    gross_cents: int  # unit shelf × quantity
    line_discount_cents: int
    ticket_discount_cents: int
    total_cents: int
    net_cents: int
    tax_cents: int
    rate_bp: int


@dataclass(frozen=True)
class TicketResult:
    lines: list[LineResult]
    subtotal_cents: int  # Σ gross
    discount_cents: int  # line + ticket discounts
    net_cents: int
    tax_cents: int
    total_cents: int
    tax_by_rate: dict[int, dict[str, int]] = field(default_factory=dict)  # rate → {net, tax, total}


def compute_ticket(lines: list[LineInput], ticket_discount_cents: int = 0) -> TicketResult:
    results_before = []
    for ln in lines:
        if ln.quantity <= 0:
            raise TaxError("quantity must be positive")
        if ln.unit_shelf_cents < 0 or ln.rate_bp < 0 or ln.line_discount_cents < 0:
            raise TaxError("amounts must be non-negative")
        gross = ln.unit_shelf_cents * ln.quantity
        if ln.line_discount_cents > gross:
            raise TaxError("line discount larger than the line")
        results_before.append(gross - ln.line_discount_cents)
    if ticket_discount_cents > sum(results_before):
        raise TaxError("ticket discount larger than the ticket")
    shares = spread(ticket_discount_cents, results_before)

    out = []
    by_rate: dict[int, dict[str, int]] = {}
    for ln, after_line, share in zip(lines, results_before, shares):
        total = after_line - share
        net, tax = split_tax(total, ln.rate_bp)
        out.append(LineResult(
            gross_cents=ln.unit_shelf_cents * ln.quantity, line_discount_cents=ln.line_discount_cents,
            ticket_discount_cents=share, total_cents=total, net_cents=net, tax_cents=tax, rate_bp=ln.rate_bp))
        bucket = by_rate.setdefault(ln.rate_bp, {"net": 0, "tax": 0, "total": 0})
        bucket["net"] += net
        bucket["tax"] += tax
        bucket["total"] += total
    return TicketResult(
        lines=out,
        subtotal_cents=sum(r.gross_cents for r in out),
        discount_cents=sum(r.line_discount_cents + r.ticket_discount_cents for r in out),
        net_cents=sum(r.net_cents for r in out),
        tax_cents=sum(r.tax_cents for r in out),
        total_cents=sum(r.total_cents for r in out),
        tax_by_rate=dict(sorted(by_rate.items())),
    )


# --- suggested prices (R4.3) ------------------------------------------------

ROUNDING_STEPS = {"none": 0, "up_1": 100, "up_5": 500, "up_10": 1000, "nearest_5": 500, "nearest_10": 1000}


def round_price(cents: int, rule: str) -> int:
    if rule not in ROUNDING_STEPS:
        raise TaxError(f"unknown rounding rule {rule}")
    step = ROUNDING_STEPS[rule]
    if step == 0:
        return cents
    if rule.startswith("up_"):
        return -(-cents // step) * step
    return _div_half_up(cents, step) * step


@dataclass(frozen=True)
class Suggestion:
    shelf_cents: int  # tax-included, rounded, floored
    net_cents: int    # pre-tax price to store for `add` SKUs
    market_mxn_cents: int


def suggested_price(market_usd_cents: int, usd_to_mxn: Decimal | str, sell_multiplier: Decimal | str,
                    rate_bp: int, rounding: str = "up_5", floor_cents: int = 500) -> Suggestion:
    """Effective market price (USD) × exchange rate × pricing rule, plus tax,
    rounded with the store's rule and never below the floor."""
    market_mxn = int((Decimal(market_usd_cents) * Decimal(str(usd_to_mxn))).quantize(Decimal(1), ROUND_HALF_UP))
    net = int((Decimal(market_mxn) * Decimal(str(sell_multiplier))).quantize(Decimal(1), ROUND_HALF_UP))
    shelf = max(round_price(shelf_from_net(net, rate_bp), rounding), floor_cents)
    return Suggestion(shelf_cents=shelf, net_cents=split_tax(shelf, rate_bp)[0], market_mxn_cents=market_mxn)


__all__ = [
    "BP", "TaxError", "shelf_from_net", "split_tax", "percent_of", "spread", "LineInput", "LineResult",
    "TicketResult", "compute_ticket", "round_price", "Suggestion", "suggested_price",
]
