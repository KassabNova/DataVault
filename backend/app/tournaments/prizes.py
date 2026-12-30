"""Prizes and attendance points (E3 R8, R9).

Rules per tournament: a place range gets a fixed amount of store credit, or a share of the collected entry fees
(`pct_bp` per place, e.g. 3500 = 35 % of the fees), and/or a product as free text. Paying posts one E2 ledger
entry per credit prize (reason `tournament_prize`) once; guests with credit must be linked to a customer or
skipped (prize recorded, not credited)."""
from __future__ import annotations

from datetime import datetime

from sqlalchemy import delete, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.customer import Customer
from app.models.tournament import PrizeRule, Tournament, TournamentMatch, TournamentPlayer, TournamentPrize, TournamentRound


class PrizeError(Exception):
    pass


def _rule_dict(r: PrizeRule) -> dict:
    return {"place_from": r.place_from, "place_to": r.place_to, "basis": r.basis, "credit_cents": r.credit_cents,
            "pct_bp": r.pct_bp, "product_text": r.product_text}


async def rules(db: AsyncSession, tid: int) -> list[PrizeRule]:
    return list((await db.execute(select(PrizeRule).where(PrizeRule.tournament_id == tid)
                                  .order_by(PrizeRule.place_from))).scalars())


async def set_rules(db: AsyncSession, t: Tournament, items: list[dict]) -> None:
    if t.prizes_paid_at:
        raise PrizeError("los premios ya se pagaron")
    taken: set[int] = set()
    for i in items:
        a, b = int(i["place_from"]), int(i.get("place_to") or i["place_from"])
        if a < 1 or b < a or b > 256:
            raise PrizeError("lugares inválidos")
        if taken & set(range(a, b + 1)):
            raise PrizeError(f"el lugar {a}–{b} se repite en otra regla")
        taken |= set(range(a, b + 1))
        basis = i.get("basis") or "fixed"
        if basis not in ("fixed", "pct_of_fees"):
            raise PrizeError("tipo de premio inválido")
        if basis == "pct_of_fees" and not (0 < int(i.get("pct_bp") or 0) <= 10000):
            raise PrizeError("el porcentaje va de 0.01 % a 100 %")
        if basis == "fixed" and int(i.get("credit_cents") or 0) < 0:
            raise PrizeError("el crédito no puede ser negativo")
        if basis == "fixed" and not int(i.get("credit_cents") or 0) and not (i.get("product_text") or "").strip():
            raise PrizeError(f"el lugar {a} no tiene premio")
    total_pct = sum(int(i.get("pct_bp") or 0) * ((int(i.get("place_to") or i["place_from"])) - int(i["place_from"]) + 1)
                    for i in items if i.get("basis") == "pct_of_fees")
    if total_pct > 10000:
        raise PrizeError("los porcentajes suman más del 100 % de las inscripciones")
    await db.execute(delete(PrizeRule).where(PrizeRule.tournament_id == t.id))
    for i in items:
        basis = i.get("basis") or "fixed"
        db.add(PrizeRule(tournament_id=t.id, place_from=int(i["place_from"]), place_to=int(i.get("place_to") or i["place_from"]),
                         basis=basis, credit_cents=int(i.get("credit_cents") or 0) if basis == "fixed" else 0,
                         pct_bp=int(i["pct_bp"]) if basis == "pct_of_fees" else None,
                         product_text=(i.get("product_text") or "").strip()[:200] or None))
    await db.flush()


def _split(pool: int, shares: list[int]) -> list[int]:
    """pool × share/10000 for each share, largest remainder so the parts add up to floor(pool × Σshares/10000)."""
    exact = [pool * s for s in shares]
    base = [e // 10000 for e in exact]
    target = pool * sum(shares) // 10000
    order = sorted(range(len(shares)), key=lambda i: -(exact[i] % 10000))
    for i in order[: target - sum(base)]:
        base[i] += 1
    return base


async def plan(db: AsyncSession, t: Tournament) -> dict:
    from app.tournaments import fees
    rs = await rules(db, t.id)
    pool = (await fees.summary(db, t))["collected_cents"]
    players = {p.final_place: p for p in (await db.execute(select(TournamentPlayer).where(
        TournamentPlayer.tournament_id == t.id, TournamentPlayer.final_place.is_not(None)))).scalars()}
    places = [(pl, r) for r in rs for pl in range(r.place_from, r.place_to + 1)]
    pct_idx = [i for i, (_, r) in enumerate(places) if r.basis == "pct_of_fees"]
    parts = dict(zip(pct_idx, _split(pool, [places[i][1].pct_bp for i in pct_idx])))
    names = {}
    ids = [p.customer_id for p in players.values() if p.customer_id]
    if ids:
        names = {c.id: c.name for c in (await db.execute(select(Customer).where(Customer.id.in_(ids)))).scalars()}
    rows = []
    for i, (pl, r) in enumerate(places):
        p = players.get(pl)
        credit = parts.get(i, 0) if r.basis == "pct_of_fees" else r.credit_cents
        rows.append({"place": pl, "player_id": p.id if p else None, "name": p.display_name if p else None,
                     "customer_id": p.customer_id if p else None, "customer_name": names.get(p.customer_id) if p else None,
                     "credit_cents": credit, "product_text": r.product_text,
                     "needs_customer": bool(p and credit and not p.customer_id)})
    paid = [{"place": x.place, "player_id": x.player_id, "credit_cents": x.credit_cents, "product_text": x.product_text,
             "credited": x.ledger_entry_id is not None}
            for x in (await db.execute(select(TournamentPrize).where(TournamentPrize.tournament_id == t.id)
                                       .order_by(TournamentPrize.place))).scalars()]
    return {"rules": [_rule_dict(r) for r in rs], "pool_cents": pool, "preview": rows,
            "total_credit_cents": sum(r["credit_cents"] for r in rows if r["player_id"]),
            "paid_at": t.prizes_paid_at.isoformat() if t.prizes_paid_at else None, "paid": paid}


async def pay(db: AsyncSession, t: Tournament, skip_player_ids: set[int], staff_id: int | None) -> dict:
    from app.services import ledger
    if t.status != "completed":
        raise PrizeError("termina el torneo antes de pagar premios")
    if t.prizes_paid_at:
        raise PrizeError("los premios de este torneo ya se pagaron")
    p = await plan(db, t)
    rows = [r for r in p["preview"] if r["player_id"]]
    if not rows:
        raise PrizeError("no hay premios que pagar")
    blocked = [r["name"] for r in rows if r["needs_customer"] and r["player_id"] not in skip_player_ids]
    if blocked:
        raise PrizeError(f"liga a un cliente o marca «sin crédito»: {', '.join(blocked)}")
    credited = 0
    for r in rows:
        entry = None
        if r["credit_cents"] and r["customer_id"]:
            entry = await ledger.post(db, r["customer_id"], "credit", r["credit_cents"], "tournament_prize", ref_type="tournament",
                                      ref_id=t.id, staff_id=staff_id, note=f"{t.name}: lugar {r['place']}")
            credited += r["credit_cents"]
        db.add(TournamentPrize(tournament_id=t.id, player_id=r["player_id"], place=r["place"], credit_cents=r["credit_cents"],
                               product_text=r["product_text"], ledger_entry_id=entry.id if entry else None,
                               paid_at=datetime.utcnow()))
    t.prizes_paid_at = datetime.utcnow()
    await db.flush()
    return {"credited_cents": credited, "prizes": len(rows)}


async def award_attendance(db: AsyncSession, t: Tournament, staff_id: int | None) -> int:
    """R9: players linked to a customer who played at least one round get the attendance points, once."""
    from app.services import loyalty
    round_ids = select(TournamentRound.id).where(TournamentRound.tournament_id == t.id)
    played = set()
    for m in (await db.execute(select(TournamentMatch).where(TournamentMatch.round_id.in_(round_ids),
                                                             TournamentMatch.result != "pending"))).scalars():
        played.add(m.player1_id)
        if m.player2_id:
            played.add(m.player2_id)
    n = 0
    ps = (await db.execute(select(TournamentPlayer).where(
        TournamentPlayer.tournament_id == t.id, TournamentPlayer.customer_id.is_not(None),
        TournamentPlayer.attendance_awarded_at.is_(None), or_(TournamentPlayer.status == "checked_in", TournamentPlayer.status == "dropped")))).scalars().all()
    for p in ps:
        if p.id not in played:
            continue
        c = await db.get(Customer, p.customer_id)
        if c is None or c.anonymized_at is not None:
            continue
        await loyalty.tournament_attendance(db, c, t.id, staff_id)   # itself refuses a second award for the same event
        p.attendance_awarded_at = datetime.utcnow()
        n += 1
    return n
