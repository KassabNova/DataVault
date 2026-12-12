"""E1 task 3: inventory service."""
import asyncio
import random

import pytest
from sqlalchemy import func, select

from app.database import async_session
from app.models.sku import Sku, StockMovement
from app.services import inventory as inv


async def make_sku(db, code="S1", qty=0, tracked=True, cost=None):
    sku = Sku(code=code, category_id="sealed", name=code, quantity=0, tracked=tracked, cost_cents=cost)
    db.add(sku)
    await db.commit()
    if qty:
        await inv.receive(db, sku.id, qty)
        await db.commit()
    return sku.id


async def test_receive_sell_and_movements(db):
    sid = await make_sku(db)
    await inv.receive(db, sid, 5, unit_cost_cents=1000, ref_type="test", ref_id=1)
    s = await inv.sell(db, sid, 2, ref_type="sale", ref_id=7)
    await db.commit()
    assert (s.quantity, s.reserved_quantity, s.cost_cents) == (3, 0, 1000)
    moves = (await db.execute(select(StockMovement).where(StockMovement.sku_id == sid).order_by(StockMovement.id))).scalars().all()
    assert [(m.delta, m.reason, m.quantity_after, m.ref_id) for m in moves] == [(5, "receive", 5, "1"), (-2, "sale", 3, "7")]


async def test_cannot_oversell(db):
    sid = await make_sku(db, qty=1)
    with pytest.raises(inv.InsufficientStock) as e:
        await inv.sell(db, sid, 2)
    assert (e.value.requested, e.value.available) == (2, 1)
    assert (await inv.state(db, sid)).quantity == 1


async def test_reserved_units_cannot_be_sold_at_the_counter(db):
    sid = await make_sku(db, qty=2)
    await inv.reserve(db, sid, 1)
    await inv.sell(db, sid, 1)
    with pytest.raises(inv.InsufficientStock):
        await inv.sell(db, sid, 1)
    s = await inv.pickup(db, sid, 1)
    assert (s.quantity, s.reserved_quantity) == (0, 0)


async def test_reserve_and_release_limits(db):
    sid = await make_sku(db, qty=2)
    with pytest.raises(inv.InsufficientStock):
        await inv.reserve(db, sid, 3)
    await inv.reserve(db, sid, 2)
    with pytest.raises(inv.InsufficientStock):
        await inv.release(db, sid, 3)
    assert (await inv.release(db, sid, 2)).reserved_quantity == 0


async def test_weighted_average_cost(db):
    sid = await make_sku(db)
    await inv.receive(db, sid, 2, unit_cost_cents=1000)
    s = await inv.receive(db, sid, 1, unit_cost_cents=1600)
    assert s.cost_cents == 1200  # (2·1000 + 1·1600) / 3
    await inv.sell(db, sid, 3)
    assert (await inv.receive(db, sid, 1, unit_cost_cents=900)).cost_cents == 900  # empty stock restarts cost
    assert (await inv.receive(db, sid, 1)).cost_cents == 900  # unknown cost keeps the average


async def test_untracked_skus_never_change(db):
    sid = await make_sku(db, tracked=False)
    s = await inv.sell(db, sid, 10)
    assert s.quantity == 0
    assert (await db.execute(select(func.count()).select_from(StockMovement))).scalar_one() == 0
    with pytest.raises(inv.InventoryError):
        await inv.receive(db, sid, 1)


async def test_adjust_and_count(db):
    sid = await make_sku(db, qty=5)
    with pytest.raises(inv.InventoryError):
        await inv.adjust(db, sid, -1, "sale")
    assert (await inv.adjust(db, sid, -1, "adjust_damaged", note="water")).quantity == 4
    assert await inv.set_counted(db, sid, 4) is None
    assert (await inv.set_counted(db, sid, 6)).quantity == 6


async def test_validation(db):
    sid = await make_sku(db, qty=1)
    for call in (lambda: inv.receive(db, sid, 0), lambda: inv.sell(db, sid, -1),
                 lambda: inv.apply(db, sid, 1, "magic"), lambda: inv.apply(db, sid, 0, "sale")):
        with pytest.raises(inv.InventoryError):
            await call()
    with pytest.raises(inv.SkuNotFound):
        await inv.state(db, 999)


async def test_two_sessions_cannot_both_sell_the_last_copy(db):
    sid = await make_sku(db, qty=1)

    async def try_sell():
        async with async_session() as s:
            try:
                await inv.sell(s, sid, 1)
                await s.commit()
                return True
            except inv.InsufficientStock:
                await s.rollback()
                return False

    results = await asyncio.gather(try_sell(), try_sell())
    assert sorted(results) == [False, True]
    assert (await inv.state(db, sid)).quantity == 0


async def test_random_operations_keep_invariants(db):
    rng = random.Random(3)
    ids = [await make_sku(db, code=f"P{i}") for i in range(3)]
    model = {i: [0, 0] for i in ids}  # quantity, reserved
    ops = ["receive", "sell", "reserve", "release", "pickup", "adjust", "restock"]
    for _ in range(400):
        sid, op, n = rng.choice(ids), rng.choice(ops), rng.randint(1, 4)
        q, r = model[sid]
        expect = {"receive": (q + n, r), "sell": (q - n, r), "reserve": (q, r + n), "release": (q, r - n),
                  "pickup": (q - n, r - n), "adjust": (q - n, r), "restock": (q + n, r)}[op]
        ok = expect[0] >= 0 and 0 <= expect[1] <= expect[0]
        call = {"receive": lambda: inv.receive(db, sid, n, unit_cost_cents=rng.randint(100, 900)),
                "sell": lambda: inv.sell(db, sid, n), "reserve": lambda: inv.reserve(db, sid, n),
                "release": lambda: inv.release(db, sid, n), "pickup": lambda: inv.pickup(db, sid, n),
                "adjust": lambda: inv.adjust(db, sid, -n, "adjust_lost"), "restock": lambda: inv.restock(db, sid, n)}[op]
        if ok:
            await call()
            model[sid] = list(expect)
        else:
            with pytest.raises(inv.InsufficientStock):
                await call()
    await db.commit()
    for sid in ids:
        s = await inv.state(db, sid)
        assert [s.quantity, s.reserved_quantity] == model[sid]
        moved = (await db.execute(select(func.sum(StockMovement.delta), func.sum(StockMovement.reserved_delta))
                                  .where(StockMovement.sku_id == sid))).one()
        assert (moved[0] or 0, moved[1] or 0) == (s.quantity, s.reserved_quantity)
