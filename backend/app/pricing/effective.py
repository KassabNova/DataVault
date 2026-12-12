"""Effective price (E4 R5): the single price used for display, binder tiers and
repricing.

Singles: Scryfall market for MTG (price_source = scryfall), TCGCSV market for
every other game; if there's no market price, TCGCSV mid; otherwise none.
Sealed: TCGCSV market, then mid.
"""
from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from decimal import Decimal

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.catalog import CurrentPrice
from app.money import apply_rate
from app.settings_registry import get_setting


@dataclass(frozen=True)
class EffectivePrice:
    finish: str
    usd_cents: int
    basis: str  # market | mid
    source: str  # tcgcsv | scryfall
    prev_usd_cents: int | None
    stale: bool
    fetched_at: datetime | None
    label: str | None

    def to_dict(self, rate: Decimal) -> dict:
        mxn = apply_rate(self.usd_cents, rate)
        prev_mxn = apply_rate(self.prev_usd_cents, rate)
        change = None
        if self.prev_usd_cents:
            change = round((self.usd_cents - self.prev_usd_cents) * 100 / self.prev_usd_cents, 1)
        return {
            "finish": self.finish, "label": self.label, "basis": self.basis, "source": self.source,
            "usd_cents": self.usd_cents, "mxn_cents": mxn, "prev_mxn_cents": prev_mxn, "change_pct": change,
            "stale": self.stale, "fetched_at": self.fetched_at.isoformat() if self.fetched_at else None,
        }


def pick(rows: list[CurrentPrice], prefer_scryfall: bool) -> list[EffectivePrice]:
    """Choose one effective price per finish from the rows of one subject."""
    by_finish: dict[str, dict[str, CurrentPrice]] = {}
    for r in rows:
        by_finish.setdefault(r.finish, {})[r.source] = r
    out = []
    for finish, sources in by_finish.items():
        order = []
        if prefer_scryfall and "scryfall" in sources:
            order.append((sources["scryfall"], "market"))
        if "tcgcsv" in sources:
            order += [(sources["tcgcsv"], "market"), (sources["tcgcsv"], "mid")]
        for row, basis in order:
            value = getattr(row, f"{basis}_cents")
            if value is not None:
                out.append(EffectivePrice(
                    finish=finish, usd_cents=value, basis=basis, source=row.source,
                    prev_usd_cents=getattr(row, f"prev_{basis}_cents"), stale=row.stale,
                    fetched_at=row.fetched_at, label=row.finish_label,
                ))
                break
    order_key = {"normal": 0, "foil": 1, "etched": 2, "none": 3}
    return sorted(out, key=lambda p: order_key.get(p.finish, 9))


async def price_dicts(db: AsyncSession, subject_type: str, subject_ids: list[str],
                      prefer_scryfall_for: set[str] | None = None) -> dict[str, list[dict]]:
    """Effective prices in API form (USD and MXN cents), keyed by subject id.
    `prefer_scryfall_for` lists subject ids whose game prices singles from Scryfall."""
    rate = await get_setting(db, "usd_to_mxn")
    prefer = prefer_scryfall_for or set()
    rows = (await db.execute(select(CurrentPrice).where(
        CurrentPrice.subject_type == subject_type, CurrentPrice.subject_id.in_(subject_ids)))).scalars().all() if subject_ids else []
    grouped: dict[str, list[CurrentPrice]] = {}
    for r in rows:
        grouped.setdefault(r.subject_id, []).append(r)
    return {sid: [p.to_dict(rate) for p in pick(rs, sid in prefer)] for sid, rs in grouped.items()}
