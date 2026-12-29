"""Tournaments on the E3 tables (task 2 rewire). Pairings and standings come
from app.tournaments.swiss; player records are derived from matches.

Responses keep the shape the current staff page uses (players with
wins/losses/draws, rounds with `pairings`), so it keeps working until the E3
staff UI (task 7) replaces it. Every tournament belongs to an event (E9).
"""
import random
import secrets
from datetime import datetime, timedelta

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.database import get_db
from app.models.event import Event
from app.models.tournament import Tournament, TournamentMatch, TournamentPlayer, TournamentRound
from app.tournaments import swiss

router = APIRouter(prefix="/api/v1/tournaments", tags=["tournaments"])
CODE_ALPHABET = "23456789ABCDEFGHJKMNPQRSTUVWXYZ"


class TournamentCreate(BaseModel):
    name: str = Field(..., min_length=1)
    game_id: str
    format: str | None = None
    max_players: int | None = Field(None, ge=2)
    entry_fee_cents: int = Field(0, ge=0)
    starts_at: datetime | None = None  # UTC; default now
    kind: str = Field("swiss", pattern="^(swiss|swiss_top_cut|single_elimination|casual)$")
    swiss_rounds: int | None = Field(None, ge=1, le=15)
    event_id: int | None = None


class PlayerRegister(BaseModel):
    name: str = Field(..., min_length=1)
    customer_id: int | None = None


class MatchResult(BaseModel):
    p1_id: int
    p2_id: int
    p1_wins: int = Field(0, ge=0)
    p2_wins: int = Field(0, ge=0)
    draws: int = Field(0, ge=0)
    draw: bool = False


async def _get(tid: int, db: AsyncSession) -> Tournament:
    t = await db.get(Tournament, tid)
    if t is None:
        raise HTTPException(404, "Tournament not found")
    return t


async def _players(db, tid) -> list[TournamentPlayer]:
    return (await db.execute(select(TournamentPlayer).where(TournamentPlayer.tournament_id == tid)
                             .order_by(TournamentPlayer.id))).scalars().all()


async def _rounds(db, tid) -> list[TournamentRound]:
    return (await db.execute(select(TournamentRound).where(TournamentRound.tournament_id == tid)
                             .order_by(TournamentRound.number))).scalars().all()


async def _matches(db, round_ids: list[int]) -> list[TournamentMatch]:
    if not round_ids:
        return []
    return (await db.execute(select(TournamentMatch).where(TournamentMatch.round_id.in_(round_ids))
                             .order_by(TournamentMatch.round_id, TournamentMatch.table_number))).scalars().all()


def _engine_match(m: TournamentMatch) -> swiss.Match | None:
    if m.result == "pending":
        return None
    if m.player2_id is None:
        return swiss.Match(m.player1_id, None, "bye")
    if m.result == "double_loss":
        return swiss.Match(m.player1_id, m.player2_id, "double_loss")
    return swiss.Match(m.player1_id, m.player2_id, (m.p1_games, m.p2_games, m.draws))


async def _standings(db, t: Tournament):
    players = await _players(db, t.id)
    rounds = [r for r in await _rounds(db, t.id) if r.stage == "swiss"]
    ms = [x for x in (_engine_match(m) for m in await _matches(db, [r.id for r in rounds])) if x]
    return players, swiss.standings([p.id for p in players], ms, t.tiebreak_profile)


def _t_dict(t: Tournament, current_round: int = 0) -> dict:
    return {"id": t.id, "event_id": t.event_id, "name": t.name, "game_id": t.game_id, "format": t.format, "status": t.status,
            "kind": t.kind, "max_players": t.max_players, "entry_fee_cents": t.entry_fee_cents, "current_round": current_round,
            "swiss_rounds": t.swiss_rounds, "public_code": t.public_code,
            "created_at": t.created_at.isoformat() if t.created_at else None}


@router.post("", status_code=201)
async def create_tournament(body: TournamentCreate, db: AsyncSession = Depends(get_db)):
    starts = body.starts_at.replace(tzinfo=None) if body.starts_at else datetime.utcnow()
    if body.event_id:
        ev = await db.get(Event, body.event_id)
        if ev is None:
            raise HTTPException(404, "event not found")
    else:
        ev = Event(kind="tournament", game_id=body.game_id, title=body.name, format=body.format, capacity=body.max_players,
                   entry_fee_cents=body.entry_fee_cents, starts_at=starts, ends_at=starts + timedelta(hours=4),
                   signup_mode="tournament", visibility="public")
        db.add(ev)
        await db.flush()
    code = "".join(secrets.choice(CODE_ALPHABET) for _ in range(6))
    t = Tournament(event_id=ev.id, name=body.name, game_id=body.game_id, format=body.format, kind=body.kind,
                   max_players=body.max_players, entry_fee_cents=body.entry_fee_cents, swiss_rounds=body.swiss_rounds,
                   public_code=code, status="registration")
    db.add(t)
    await db.commit()
    return _t_dict(t)


@router.get("")
async def list_tournaments(db: AsyncSession = Depends(get_db)):
    rows = (await db.execute(select(Tournament).order_by(Tournament.id.desc()))).scalars().all()
    out = []
    for t in rows:
        out.append(_t_dict(t, len(await _rounds(db, t.id))))
    return out


@router.get("/{tid}")
async def get_tournament(tid: int, db: AsyncSession = Depends(get_db)):
    t = await _get(tid, db)
    players, st = await _standings(db, t)
    rounds = await _rounds(db, tid)
    matches = await _matches(db, [r.id for r in rounds])
    names = {p.id: p.display_name for p in players}
    rec = {r.player: r for r in st}
    return {
        **_t_dict(t, len(rounds)),
        "suggested_rounds": swiss.suggested_rounds(sum(1 for p in players if p.status == "checked_in") or len(players)),
        "players": [{"id": p.id, "name": p.display_name, "customer_id": p.customer_id, "status": p.status,
                     "wins": rec[p.id].wins, "losses": rec[p.id].losses, "draws": rec[p.id].draws, "points": rec[p.id].mp,
                     "omw": float(rec[p.id].omw), "rank": rec[p.id].rank, "dropped": p.status == "dropped"} for p in players],
        "standings": [{"rank": r.rank, "id": r.player, "name": names.get(r.player), "points": r.mp,
                       "record": f"{r.wins}-{r.losses}-{r.draws}", "omw": round(float(r.omw) * 100, 2),
                       "gw": round(float(r.gwp) * 100, 2), "ogw": round(float(r.ogw) * 100, 2)} for r in st],
        "rounds": [{"round": r.number, "stage": r.stage, "status": r.status, "pairings": [{
            "table": m.table_number, "p1_id": m.player1_id, "p1_name": names.get(m.player1_id),
            "p2_id": m.player2_id, "p2_name": names.get(m.player2_id) if m.player2_id else "BYE",
            "reported": m.result != "pending",
            "result": None if m.result in ("pending", "bye") else {"p1_wins": m.p1_games, "p2_wins": m.p2_games,
                                                                  "draws": m.draws, "draw": m.result == "draw"}}
            for m in matches if m.round_id == r.id]} for r in rounds],
    }


@router.post("/{tid}/players")
async def register_player(tid: int, body: PlayerRegister, db: AsyncSession = Depends(get_db)):
    t = await _get(tid, db)
    rounds = await _rounds(db, tid)
    if t.status not in ("registration", "in_progress") or (t.status == "in_progress" and len(rounds) >= t.late_reg_until_round):
        raise HTTPException(400, "Registration is closed")
    players = [p for p in await _players(db, tid) if p.status not in ("cancelled",)]
    if t.max_players and len(players) >= t.max_players:
        raise HTTPException(400, "Tournament is full")
    if body.customer_id and any(p.customer_id == body.customer_id for p in players):
        raise HTTPException(409, "ese cliente ya está inscrito")
    p = TournamentPlayer(tournament_id=tid, display_name=body.name.strip(), customer_id=body.customer_id,
                         status="checked_in", checked_in_at=datetime.utcnow())
    db.add(p)
    await db.commit()
    return {"id": p.id, "name": p.display_name}


@router.delete("/{tid}/players/{player_id}")
async def drop_player(tid: int, player_id: int, db: AsyncSession = Depends(get_db)):
    p = await db.get(TournamentPlayer, player_id)
    if p is None or p.tournament_id != tid:
        raise HTTPException(404, "Player not found")
    p.status = "dropped"
    p.dropped_after_round = len(await _rounds(db, tid))
    await db.commit()
    return {"id": p.id, "dropped": True}


async def _pair_next(db, t: Tournament) -> dict:
    rounds = await _rounds(db, t.id)
    players, st = await _standings(db, t)
    active = {p.id for p in players if p.status == "checked_in"}
    if len(active) < 2:
        raise HTTPException(400, "Need at least 2 players")
    matches = await _matches(db, [r.id for r in rounds])
    played = {frozenset((m.player1_id, m.player2_id)) for m in matches if m.player2_id}
    byes: dict[int, int] = {}
    for m in matches:
        if m.player2_id is None:
            byes[m.player1_id] = byes.get(m.player1_id, 0) + 1
    number = len(rounds) + 1
    if t.pairing_seed is None:
        t.pairing_seed = random.randrange(1, 2**31)
    p = swiss.pair_round([r.player for r in st if r.player in active], played, byes, number, seed=t.pairing_seed)
    rnd = TournamentRound(tournament_id=t.id, number=number, stage="swiss", status="in_progress", started_at=datetime.utcnow(),
                          timer_ends_at=datetime.utcnow() + timedelta(minutes=t.round_minutes))
    db.add(rnd)
    await db.flush()
    for i, (a, b) in enumerate(p.tables, 1):
        db.add(TournamentMatch(round_id=rnd.id, table_number=i, player1_id=a, player2_id=b))
    if p.bye:
        db.add(TournamentMatch(round_id=rnd.id, table_number=len(p.tables) + 1, player1_id=p.bye, player2_id=None,
                               p1_games=2, result="bye", reported_at=datetime.utcnow()))
    await db.commit()
    names = {pl.id: pl.display_name for pl in players}
    return {"round": number, "rematches": p.rematches, "pairings": [
        {"table": i, "p1_id": a, "p1_name": names[a], "p2_id": b, "p2_name": names[b], "reported": False}
        for i, (a, b) in enumerate(p.tables, 1)] + ([{"p1_id": p.bye, "p1_name": names[p.bye], "p2_id": None, "p2_name": "BYE",
                                                       "reported": True}] if p.bye else [])}


@router.post("/{tid}/start")
async def start_tournament(tid: int, db: AsyncSession = Depends(get_db)):
    t = await _get(tid, db)
    if t.status != "registration":
        raise HTTPException(400, "Already started")
    t.status = "in_progress"
    t.swiss_rounds = t.swiss_rounds or swiss.suggested_rounds(len([p for p in await _players(db, tid) if p.status == "checked_in"]))
    return await _pair_next(db, t)


async def _current(db, t: Tournament) -> TournamentRound:
    rounds = await _rounds(db, t.id)
    if not rounds:
        raise HTTPException(404, "Round not found")
    return rounds[-1]


@router.post("/{tid}/next-round")
async def next_round(tid: int, db: AsyncSession = Depends(get_db)):
    t = await _get(tid, db)
    if t.status != "in_progress":
        raise HTTPException(400, "Tournament not in progress")
    cur = await _current(db, t)
    pending = [m for m in await _matches(db, [cur.id]) if m.result == "pending"]
    if pending:
        raise HTTPException(400, f"Submit all match results before advancing ({len(pending)} matches pending)")
    cur.status = "finished"
    return await _pair_next(db, t)


async def _find(db, t: Tournament, p1: int, p2: int) -> TournamentMatch:
    cur = await _current(db, t)
    for m in await _matches(db, [cur.id]):
        if {m.player1_id, m.player2_id} == {p1, p2}:
            return m
    raise HTTPException(404, "Pairing not found in current round")


@router.post("/{tid}/results")
async def submit_results(tid: int, body: MatchResult, db: AsyncSession = Depends(get_db)):
    t = await _get(tid, db)
    if t.status != "in_progress":
        raise HTTPException(400, "Tournament not in progress")
    m = await _find(db, t, body.p1_id, body.p2_id)
    if m.result != "pending":
        raise HTTPException(400, "Match result already submitted for this pairing")
    a, b = (body.p1_wins, body.p2_wins) if m.player1_id == body.p1_id else (body.p2_wins, body.p1_wins)
    if body.draw and a == b == 0:
        m.result, m.draws = "draw", max(body.draws, 0)
    else:
        m.p1_games, m.p2_games, m.draws = a, b, body.draws
        m.result = "p1" if a > b else "p2" if b > a else "draw"
    m.reported_at = datetime.utcnow()
    await db.commit()
    remaining = [x for x in await _matches(db, [m.round_id]) if x.result == "pending"]
    return {"match_id": m.id, "result": m.result, "round_complete": not remaining}


@router.post("/{tid}/results/undo")
async def undo_result(tid: int, body: MatchResult, db: AsyncSession = Depends(get_db)):
    t = await _get(tid, db)
    if t.status != "in_progress":
        raise HTTPException(400, "Tournament not in progress")
    m = await _find(db, t, body.p1_id, body.p2_id)
    if m.result in ("pending", "bye"):
        raise HTTPException(404, "Pairing not found or not yet reported")
    m.result, m.p1_games, m.p2_games, m.draws, m.reported_at = "pending", 0, 0, 0, None
    await db.commit()
    return {"status": "undone", "p1_id": body.p1_id, "p2_id": body.p2_id}


@router.post("/{tid}/complete")
async def complete_tournament(tid: int, db: AsyncSession = Depends(get_db)):
    t = await _get(tid, db)
    players, st = await _standings(db, t)
    names = {p.id: p.display_name for p in players}
    for r in st:
        p = next(x for x in players if x.id == r.player)
        p.final_place = r.rank
    t.status, t.completed_at = "completed", datetime.utcnow()
    ev = await db.get(Event, t.event_id)
    if ev:
        ev.status = "completed"
    await db.commit()
    return {"status": "completed", "standings": [{"rank": r.rank, "name": names.get(r.player), "wins": r.wins, "losses": r.losses,
                                                  "draws": r.draws, "points": r.mp} for r in st]}
