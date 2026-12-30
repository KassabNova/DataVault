"""Player history (E3 R10.1): a customer's tournaments with date, place, record and prizes."""
from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.event import Event
from app.models.tournament import Tournament, TournamentPlayer, TournamentPrize


async def for_customer(db: AsyncSession, customer_id: int, limit: int = 50) -> list[dict]:
    from app.routers.tournaments import _standings   # records are derived from matches
    rows = (await db.execute(select(TournamentPlayer, Tournament, Event)
                             .join(Tournament, Tournament.id == TournamentPlayer.tournament_id)
                             .join(Event, Event.id == Tournament.event_id)
                             .where(TournamentPlayer.customer_id == customer_id,
                                    TournamentPlayer.status.in_(("checked_in", "dropped", "registered")),
                                    Tournament.status != "cancelled")
                             .order_by(Event.starts_at.desc()).limit(limit))).all()
    prizes = {}
    if rows:
        for pz in (await db.execute(select(TournamentPrize).where(TournamentPrize.player_id.in_([p.id for p, _, _ in rows])))).scalars():
            prizes[pz.player_id] = pz
    out = []
    for p, t, e in rows:
        rec = None
        if t.status != "registration":
            players, st = await _standings(db, t)
            r = next((x for x in st if x.player == p.id), None)
            if r:
                rec = {"wins": r.wins, "losses": r.losses, "draws": r.draws, "points": r.mp, "rank": r.rank}
            n = len(players)
        else:
            n = None
        pz = prizes.get(p.id)
        out.append({"tournament_id": t.id, "event_id": e.id, "public_code": t.public_code, "name": t.name, "game_id": t.game_id,
                    "format": t.format, "starts_at": e.starts_at.isoformat(), "status": t.status, "player_status": p.status,
                    "players": n, "final_place": p.final_place, "record": rec,
                    "prize": {"credit_cents": pz.credit_cents if pz.ledger_entry_id else 0, "product_text": pz.product_text} if pz else None})
    return out
