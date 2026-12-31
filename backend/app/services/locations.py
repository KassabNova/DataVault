"""Drawers, stacks and binders (E5 task 8). Only singles are located; everything else stays location-less."""
from __future__ import annotations

from sqlalchemy import func, select, text
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.location import Location, LocationStock

HOLDING = "SIN"


class LocationError(ValueError):
    pass


async def holding(db: AsyncSession) -> Location:
    loc = (await db.execute(select(Location).where(Location.code == HOLDING))).scalar_one_or_none()
    if loc is None:
        loc = Location(kind="holding", code=HOLDING, label="Sin ubicar")
        db.add(loc)
        await db.flush()
    return loc


async def _add(db, location_id: int, sku_id: int, qty: int) -> None:
    row = await db.get(LocationStock, (location_id, sku_id))
    if row is None:
        if qty < 0:
            raise LocationError("no hay piezas en esa ubicación")
        db.add(LocationStock(location_id=location_id, sku_id=sku_id, qty=qty))
    else:
        if row.qty + qty < 0:
            raise LocationError(f"esa ubicación solo tiene {row.qty}")
        row.qty += qty
        if row.qty == 0:
            await db.delete(row)
    await db.flush()


async def on_stock_change(db: AsyncSession, sku_id: int, delta: int, location_id: int | None = None) -> None:
    """Called by inventory.apply for tracked singles. In: to `location_id` or 'Sin ubicar'.
    Out: from `location_id` first, then 'Sin ubicar', then the fullest locations."""
    if delta == 0:
        return
    if delta > 0:
        await _add(db, location_id or (await holding(db)).id, sku_id, delta)
        return
    need = -delta
    rows = (await db.execute(select(LocationStock).where(LocationStock.sku_id == sku_id))).scalars().all()
    hold = (await holding(db)).id
    rows.sort(key=lambda r: (r.location_id != location_id, r.location_id != hold, -r.qty))
    for r in rows:
        take = min(need, r.qty)
        if take:
            await _add(db, r.location_id, sku_id, -take)
            need -= take
        if not need:
            break
    if need:   # stock existed before locations were tracked for it
        raise LocationError(f"las ubicaciones del SKU {sku_id} no cuadran con la existencia")


async def move(db: AsyncSession, sku_id: int, from_id: int, to_id: int, qty: int) -> None:
    if qty <= 0 or from_id == to_id:
        raise LocationError("cantidad o ubicaciones no válidas")
    to = await db.get(Location, to_id)
    if to is None or not to.active or to.kind == "drawer":
        raise LocationError("el destino debe ser una pila, carpeta o vitrina activa")
    await _add(db, from_id, sku_id, -qty)
    await _add(db, to_id, sku_id, qty)


async def next_drawer_code(db: AsyncSession) -> str:
    codes = (await db.execute(select(Location.code).where(Location.kind == "drawer"))).scalars().all()
    n = max((int(c[1:]) for c in codes if c[1:].isdigit()), default=0) + 1
    return f"D{n:02d}"


async def next_stack_code(db: AsyncSession, drawer: Location) -> str:
    codes = (await db.execute(select(Location.code).where(Location.parent_id == drawer.id))).scalars().all()
    n = max((int(c.rsplit("-S", 1)[1]) for c in codes if "-S" in c and c.rsplit("-S", 1)[1].isdigit()), default=0) + 1
    return f"{drawer.code}-S{n:02d}"


async def next_binder_code(db: AsyncSession) -> str:
    codes = (await db.execute(select(Location.code).where(Location.kind.in_(("binder", "case"))))).scalars().all()
    n = max((int(c[1:]) for c in codes if c[1:].isdigit()), default=0) + 1
    return f"B{n:02d}"


async def where(db: AsyncSession, sku_ids: list[int]) -> dict[int, list[dict]]:
    if not sku_ids:
        return {}
    rows = (await db.execute(select(LocationStock, Location).join(Location, Location.id == LocationStock.location_id)
                             .where(LocationStock.sku_id.in_(sku_ids)).order_by(Location.code))).all()
    out: dict[int, list[dict]] = {}
    for s, l in rows:
        out.setdefault(s.sku_id, []).append({"location_id": l.id, "code": l.code, "label": l.label, "kind": l.kind, "qty": s.qty})
    return out


async def mismatches(db: AsyncSession) -> list[tuple[int, int, int]]:
    """(sku_id, quantity, located) for tracked singles where the invariant is broken. Empty = healthy."""
    rows = (await db.execute(text(
        "SELECT s.id, s.quantity, COALESCE((SELECT SUM(qty) FROM location_stock ls WHERE ls.sku_id = s.id), 0) "
        "FROM sku s WHERE s.category_id = 'single' AND s.tracked = 1"))).all()
    return [(a, b, c) for a, b, c in rows if b != c]


async def counts(db: AsyncSession) -> dict[int, tuple[int, int]]:
    """location_id -> (distinct skus, units)."""
    return {lid: (n, u) for lid, n, u in (await db.execute(select(LocationStock.location_id, func.count(), func.sum(LocationStock.qty))
                                                            .group_by(LocationStock.location_id))).all()}


# ---- placement planner (E5 task 10) ---------------------------------------------------------
# Binders are separated by game (customers browse them); drawers and stacks may mix games, unless a
# drawer has a game set, then only that game's cards go in it. Tier uses the market price (TCGplayer × rate),
# falling back to the shelf price for cards without one.

async def plan(db: AsyncSession, drawer_id: int, game_id: str | None = None) -> dict:
    from app.models.sku import Sku
    from app.settings_registry import get_setting
    drawer = await db.get(Location, drawer_id)
    if drawer is None or drawer.kind != "drawer" or not drawer.active:
        raise LocationError("elige un cajón activo")
    cap, refill = int(await get_setting(db, "stack_capacity")), int(await get_setting(db, "stack_refill_below"))
    special, super_ = int(await get_setting(db, "binder_special_cents")), int(await get_setting(db, "binder_super_cents"))
    hold = await holding(db)
    q = (select(LocationStock, Sku).join(Sku, Sku.id == LocationStock.sku_id)
         .where(LocationStock.location_id == hold.id, Sku.category_id == "single"))
    only = game_id or drawer.game_id
    if only:
        q = q.where(Sku.game_id == only)
    rows = (await db.execute(q.order_by(Sku.game_id, Sku.name, Sku.id))).all()
    binders = (await db.execute(select(Location).where(Location.kind == "binder", Location.active.is_(True)))).scalars().all()

    from app.services import skus as sku_svc

    async def market_cents(sku) -> int:
        """TCGplayer market × exchange rate (MXN, before tax); the shelf price when there's no market price."""
        try:
            sug = await sku_svc.price_suggestion(db, sku, basis="market")
        except sku_svc.SkuError:
            sug = {}
        return sug.get("base_mxn_cents") if sug.get("available") else (sku.shelf_price_cents or 0)

    async def binder_for(sku) -> tuple[str | None, Location | None, int]:
        price = await market_cents(sku)
        tier = "super" if price >= super_ else "special" if price >= special else None
        if tier is None:
            return None, None, price
        match = [b for b in binders if b.tier == tier and b.game_id == sku.game_id] or [b for b in binders if b.tier == tier and not b.game_id]
        return tier, (match[0] if match else None), price

    binder_items, stack_units = [], []
    for ls, s in rows:
        tier, b, price = await binder_for(s)
        if tier:
            binder_items.append({"sku_id": s.id, "name": s.name, "game_id": s.game_id, "qty": ls.qty, "tier": tier, "market_cents": price,
                                 "location_id": b.id if b else None, "code": b.code if b else None, "label": b.label if b else None})
        else:
            stack_units.append((s, ls.qty))

    c = await counts(db)
    stacks = (await db.execute(select(Location).where(Location.parent_id == drawer.id, Location.kind == "stack",
                                                      Location.active.is_(True)).order_by(Location.code))).scalars().all()
    targets = [{"location_id": st.id, "code": st.code, "label": st.label, "new": False, "space": cap - c.get(st.id, (0, 0))[1],
                "before": c.get(st.id, (0, 0))[1]} for st in stacks]
    targets = [t for t in targets if t["space"] > 0]
    targets.sort(key=lambda t: (t["before"] >= refill, t["code"]))   # stacks below the refill line first
    next_n = max((int(st.code.rsplit("-S", 1)[1]) for st in stacks if st.code.rsplit("-S", 1)[1].isdigit()), default=0)
    out, pos, ti = [], 0, 0
    for s, qty in stack_units:
        while qty:
            if ti == len(targets):
                next_n += 1
                targets.append({"location_id": None, "code": f"{drawer.code}-S{next_n:02d}", "label": None, "new": True, "space": cap, "before": 0})
            t = targets[ti]
            take = min(qty, t["space"])
            if not out or out[-1]["code"] != t["code"]:
                out.append({**{k: t[k] for k in ("location_id", "code", "label", "new", "before")}, "from": pos + 1, "to": pos, "items": []})
            out[-1]["items"].append({"sku_id": s.id, "name": s.name, "game_id": s.game_id, "qty": take})
            out[-1]["to"] += take
            pos += take
            t["space"] -= take
            qty -= take
            if t["space"] == 0:
                ti += 1
    drawer_stacks = len(stacks) + sum(1 for o in out if o["new"])
    return {"drawer": {"id": drawer.id, "code": drawer.code, "label": drawer.label}, "stacks": out, "binders": binder_items,
            "units_to_stacks": pos, "units_to_binders": sum(b["qty"] for b in binder_items),
            "missing_binders": sorted({f"{b['tier']}:{b['game_id'] or '-'}" for b in binder_items if not b["location_id"]}),
            "drawer_full": drawer_stacks > int(await get_setting(db, "drawer_capacity"))}


async def apply_plan(db: AsyncSession, drawer_id: int, game_id: str | None = None) -> dict:
    """Recompute and carry out the plan; binder items without a matching binder stay in 'Sin ubicar'."""
    p = await plan(db, drawer_id, game_id)
    hold = (await holding(db)).id
    moved = 0
    for st in p["stacks"]:
        lid = st["location_id"]
        if lid is None:
            loc = Location(kind="stack", parent_id=drawer_id, code=st["code"], game_id=None)
            db.add(loc)
            await db.flush()
            lid = st["location_id"] = loc.id
        for it in st["items"]:
            await move(db, it["sku_id"], hold, lid, it["qty"])
            moved += it["qty"]
    for b in p["binders"]:
        if b["location_id"]:
            await move(db, b["sku_id"], hold, b["location_id"], b["qty"])
            moved += b["qty"]
    p["moved"] = moved
    return p


# ---- maintenance: disband and audit (E5 task 13) --------------------------------------------

async def disband(db: AsyncSession, location_id: int) -> int:
    """Send everything in a stack or binder back to 'Sin ubicar' (to be refiled with Acomodar). The stack keeps its code."""
    l = await db.get(Location, location_id)
    if l is None or l.kind not in ("stack", "binder", "case"):
        raise LocationError("solo se deshacen pilas o carpetas")
    hold = (await holding(db)).id
    moved = 0
    for row in (await db.execute(select(LocationStock).where(LocationStock.location_id == location_id))).scalars().all():
        qty = row.qty
        await move(db, row.sku_id, location_id, hold, qty)
        moved += qty
    return moved


async def audit_diff(db: AsyncSession, location_id: int, counted: dict[int, int]) -> list[dict]:
    """Recorded vs counted per SKU for one place. `counted` = sku_id -> units found."""
    from app.models.sku import Sku
    rec = {r.sku_id: r.qty for r in (await db.execute(select(LocationStock).where(LocationStock.location_id == location_id))).scalars()}
    ids = set(rec) | set(counted)
    names = {s.id: s for s in (await db.execute(select(Sku).where(Sku.id.in_(ids)))).scalars()} if ids else {}
    out = []
    for sid in sorted(ids, key=lambda i: names[i].name if i in names else ""):
        r, c = rec.get(sid, 0), counted.get(sid, 0)
        out.append({"sku_id": sid, "code": names[sid].code, "name": names[sid].name, "recorded": r, "counted": c, "diff": c - r,
                    "single": names[sid].category_id == "single"})
    return out


async def audit_apply(db: AsyncSession, location_id: int, counted: dict[int, int], accept: set[int], staff_id: int | None = None) -> int:
    """Accepted differences change stock in this place (found / lost); the rest are left as they were."""
    from app.services import inventory
    changed = 0
    for d in await audit_diff(db, location_id, counted):
        if d["sku_id"] not in accept or not d["diff"] or not d["single"]:
            continue
        reason = "adjust_found" if d["diff"] > 0 else "adjust_lost"
        await inventory.apply(db, d["sku_id"], d["diff"], reason, location_id=location_id, ref_type="location_audit",
                              ref_id=location_id, staff_user_id=staff_id, note="auditoría de ubicación")
        changed += abs(d["diff"])
    return changed


# ---- binder move report (E5 R11) -------------------------------------------------------------

async def binder_report(db: AsyncSession) -> dict:
    """Singles whose place no longer matches their market price: into a binder, up to súper, down to
    especial, or back to the stacks. Market = TCGplayer × rate before tax; shelf price when there's none."""
    from app.models.sku import Sku
    from app.services import skus as sku_svc
    from app.settings_registry import get_setting
    special, super_ = int(await get_setting(db, "binder_special_cents")), int(await get_setting(db, "binder_super_cents"))
    rows = (await db.execute(select(LocationStock, Location, Sku).join(Location, Location.id == LocationStock.location_id)
                             .join(Sku, Sku.id == LocationStock.sku_id).where(Sku.category_id == "single"))).all()
    binders = (await db.execute(select(Location).where(Location.kind == "binder", Location.active.is_(True)))).scalars().all()
    prices: dict[int, int] = {}
    out: dict[str, list] = {"to_binder": [], "upgrade": [], "downgrade": [], "to_stacks": []}
    for ls, l, s in rows:
        if s.id not in prices:
            try:
                sug = await sku_svc.price_suggestion(db, s, basis="market")
            except sku_svc.SkuError:
                sug = {}
            prices[s.id] = sug.get("base_mxn_cents") if sug.get("available") else (s.shelf_price_cents or 0)
        price = prices[s.id]
        want = "super" if price >= super_ else "special" if price >= special else None
        have = l.tier if l.kind == "binder" else None
        if want == have or (l.kind == "case"):
            continue
        target = next((b for b in binders if b.tier == want and b.game_id == s.game_id), None) or \
            next((b for b in binders if b.tier == want and not b.game_id), None) if want else None
        item = {"sku_id": s.id, "code": s.code, "name": s.name, "game_id": s.game_id, "qty": ls.qty, "market_cents": price,
                "from_id": l.id, "from_code": l.code, "from_label": l.label, "to_tier": want,
                "to_id": target.id if target else None, "to_code": target.code if target else None}
        key = "to_binder" if have is None else "to_stacks" if want is None else "upgrade" if want == "super" else "downgrade"
        out[key].append(item)
    for k in out:
        out[k].sort(key=lambda i: -i["market_cents"])
    out["total"] = sum(len(v) for k, v in out.items() if isinstance(v, list))
    return out


# ---- one-click: «Acomodar todo» -------------------------------------------------------------

TIER_LABEL = {"special": "especial", "super": "súper"}


async def auto_plan(db: AsyncSession, apply: bool = False) -> dict:
    """Everything in «Sin ubicar», sorted the recommended way: one drawer per game (an existing drawer of that game,
    else a new one), stacks filled in name order, cards above the binder prices into that game's binder (created
    when missing). Without `apply` it runs inside a savepoint and rolls back, so the preview is exactly what
    «Aplicar» will do. Caller commits when applying."""
    from app.models.sku import Sku
    hold = await holding(db)
    games = [g for (g,) in (await db.execute(select(Sku.game_id).join(LocationStock, LocationStock.sku_id == Sku.id)
                                             .where(LocationStock.location_id == hold.id, Sku.category_id == "single")
                                             .distinct().order_by(Sku.game_id))).all()]
    out = {"groups": [], "new_drawers": [], "new_binders": [], "moved": 0, "left": 0}
    sp = None if apply else await db.begin_nested()
    try:
        for game in games:
            drawer = (await db.execute(select(Location).where(Location.kind == "drawer", Location.active.is_(True),
                                                             Location.game_id == game).order_by(Location.code))).scalars().first()
            new_drawer = drawer is None
            if new_drawer:
                drawer = Location(kind="drawer", code=await next_drawer_code(db), label=f"Cajón {game or 'mezclado'}", game_id=game)
                db.add(drawer)
                await db.flush()
                out["new_drawers"].append({"code": drawer.code, "label": drawer.label, "game_id": game})
            pre = await plan(db, drawer.id, game)
            for tier_game in pre["missing_binders"]:                 # "special:riftbound"
                tier, g = tier_game.split(":", 1)
                g = None if g == "-" else g
                b = Location(kind="binder", code=await next_binder_code(db), tier=tier, game_id=g,
                             label=f"{g or 'Varios'} {TIER_LABEL.get(tier, tier)}")
                db.add(b)
                await db.flush()
                out["new_binders"].append({"code": b.code, "label": b.label, "tier": tier, "game_id": g})
            done = await apply_plan(db, drawer.id, game)
            out["moved"] += done["moved"]
            out["groups"].append({"game_id": game, "drawer": {"code": drawer.code, "label": drawer.label, "new": new_drawer},
                                  "stacks": [{k: s[k] for k in ("code", "new", "before", "from", "to")} | {"cards": len(s["items"]),
                                              "items": [{"sku_id": i["sku_id"], "name": i["name"], "qty": i["qty"]} for i in s["items"]]}
                                             for s in done["stacks"]],
                                  "binders": [{"code": b["code"], "tier": b["tier"], "qty": b["qty"], "name": b["name"]} for b in done["binders"]],
                                  "units_to_stacks": done["units_to_stacks"], "units_to_binders": done["units_to_binders"],
                                  "drawer_full": done["drawer_full"]})
        out["left"] = (await counts(db)).get(hold.id, (0, 0))[1]
    finally:
        if sp is not None:
            await sp.rollback()
    return out
