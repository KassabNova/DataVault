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
from fastapi.responses import Response
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.database import get_db
from app.security.deps import Actor, actor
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
    check_in: bool = True   # at the counter the player is here; online sign-ups arrive as "registered"


SEATED = ("registered", "checked_in")   # take a seat; waitlist and cancelled don't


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
    """Standings over players who are in the event (not signed-up no-shows, the waiting list or cancellations)."""
    players = [p for p in await _players(db, t.id) if p.status in ("checked_in", "dropped")]
    rounds = [r for r in await _rounds(db, t.id) if r.stage == "swiss"]
    ms = [x for x in (_engine_match(m) for m in await _matches(db, [r.id for r in rounds])) if x]
    return players, swiss.standings([p.id for p in players], ms, t.tiebreak_profile)


def _t_dict(t: Tournament, current_round: int = 0) -> dict:
    return {"id": t.id, "event_id": t.event_id, "name": t.name, "game_id": t.game_id, "format": t.format, "status": t.status,
            "kind": t.kind, "max_players": t.max_players, "entry_fee_cents": t.entry_fee_cents, "current_round": current_round,
            "swiss_rounds": t.swiss_rounds, "public_code": t.public_code, "round_minutes": t.round_minutes,
            "top_cut_size": t.top_cut_size, "late_reg_until_round": t.late_reg_until_round,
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
    _, st = await _standings(db, t)
    players = await _players(db, tid)
    rounds = await _rounds(db, tid)
    matches = await _matches(db, [r.id for r in rounds])
    names = {p.id: p.display_name for p in players}
    rec = {r.player: r for r in st}
    return {
        **_t_dict(t, len(rounds)),
        "suggested_rounds": swiss.suggested_rounds(sum(1 for p in players if p.status == "checked_in") or len(players)),
        "players": [{"id": p.id, "name": p.display_name, "customer_id": p.customer_id, "status": p.status,
                     "payment_status": p.payment_status, "waive_reason": p.waive_reason, "final_place": p.final_place,
                     **({"wins": rec[p.id].wins, "losses": rec[p.id].losses, "draws": rec[p.id].draws, "points": rec[p.id].mp,
                         "omw": float(rec[p.id].omw), "rank": rec[p.id].rank} if p.id in rec else
                        {"wins": 0, "losses": 0, "draws": 0, "points": 0, "omw": 0.0, "rank": None}),
                     "dropped": p.status == "dropped"} for p in players],
        "timer": _timer(rounds[-1] if rounds and t.status == "in_progress" else None, t),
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


async def add_player(db, t: Tournament, name: str, customer_id: int | None, check_in: bool) -> TournamentPlayer:
    """Seat a player, or put them on the waiting list when the tournament is full. Shared with online sign-up."""
    rounds = await _rounds(db, t.id)
    if t.status not in ("registration", "in_progress") or (t.status == "in_progress" and len(rounds) >= t.late_reg_until_round):
        raise HTTPException(400, "Registration is closed")
    players = await _players(db, t.id)
    if customer_id:
        old = next((p for p in players if p.customer_id == customer_id), None)
        if old and old.status not in ("cancelled",):
            raise HTTPException(409, "ese cliente ya está inscrito")
    full = t.max_players is not None and sum(p.status in SEATED for p in players) >= t.max_players
    status = "waitlist" if full else ("checked_in" if check_in else "registered")
    if t.status == "in_progress" and status == "registered":
        status = "checked_in"   # late registration: they're at the store
    p = TournamentPlayer(tournament_id=t.id, display_name=name.strip(), customer_id=customer_id, status=status,
                         checked_in_at=datetime.utcnow() if status == "checked_in" else None)
    db.add(p)
    await db.flush()
    return p


async def promote_waitlist(db, t: Tournament) -> list[TournamentPlayer]:
    """Fill free seats from the waiting list in sign-up order (before the event starts)."""
    if t.status != "registration":
        return []
    players = await _players(db, t.id)
    free = (t.max_players - sum(p.status in SEATED for p in players)) if t.max_players else 10**6
    moved = []
    for p in sorted((p for p in players if p.status == "waitlist"), key=lambda p: (p.signed_up_at or datetime.min, p.id)):
        if free <= 0:
            break
        p.status, free = "registered", free - 1
        moved.append(p)
    if moved:   # R2.1: tell them a seat opened up
        from app.models.customer import Customer
        from app import email
        from app.services.signups import event_url, when_text
        ev = await db.get(Event, t.event_id)
        for p in moved:
            c = await db.get(Customer, p.customer_id) if p.customer_id else None
            if ev and c and c.is_active and c.anonymized_at is None:
                await email.send(db, c.email, "event_spot", c.locale, name=c.name.split(" ")[0], url=event_url(ev),
                                 title=ev.title, when=when_text(ev), place="")
    return moved


@router.post("/{tid}/players")
async def register_player(tid: int, body: PlayerRegister, db: AsyncSession = Depends(get_db)):
    t = await _get(tid, db)
    p = await add_player(db, t, body.name, body.customer_id, body.check_in)
    await db.commit()
    return {"id": p.id, "name": p.display_name, "status": p.status}


@router.post("/{tid}/players/{player_id}/check-in")
async def check_in_player(tid: int, player_id: int, db: AsyncSession = Depends(get_db)):
    t = await _get(tid, db)
    p = await db.get(TournamentPlayer, player_id)
    if p is None or p.tournament_id != tid:
        raise HTTPException(404, "Player not found")
    if p.status == "waitlist":
        raise HTTPException(409, "está en lista de espera; libera un lugar o sube el cupo")
    if p.status not in ("registered", "checked_in"):
        raise HTTPException(409, "este jugador ya no está inscrito")
    if t.status == "in_progress" and len(await _rounds(db, tid)) >= t.late_reg_until_round:
        raise HTTPException(400, "Registration is closed")
    p.status, p.checked_in_at = "checked_in", p.checked_in_at or datetime.utcnow()
    await db.commit()
    return {"id": p.id, "status": p.status}


@router.delete("/{tid}/players/{player_id}")
async def drop_player(tid: int, player_id: int, db: AsyncSession = Depends(get_db)):
    """Before the first round: the sign-up is cancelled and the seat goes to the waiting list.
    After: the player is dropped (kept in standings, not paired again)."""
    t = await _get(tid, db)
    p = await db.get(TournamentPlayer, player_id)
    if p is None or p.tournament_id != tid:
        raise HTTPException(404, "Player not found")
    rounds = len(await _rounds(db, tid))
    if rounds == 0:
        p.status = "cancelled"
        await db.flush()
        await promote_waitlist(db, t)
    else:
        p.status, p.dropped_after_round = "dropped", rounds
    await db.commit()
    return {"id": p.id, "dropped": True, "status": p.status}


class TournamentEdit(BaseModel):
    name: str | None = Field(None, min_length=1)
    format: str | None = None
    kind: str | None = Field(None, pattern="^(swiss|swiss_top_cut|single_elimination|casual)$")
    max_players: int | None = Field(None, ge=2)
    swiss_rounds: int | None = Field(None, ge=1, le=15)
    top_cut_size: int | None = Field(None, ge=0, le=64)
    round_minutes: int | None = Field(None, ge=5, le=240)
    late_reg_until_round: int | None = Field(None, ge=0, le=15)
    entry_fee_cents: int | None = Field(None, ge=0)
    rules_notes: str | None = None


@router.patch("/{tid}")
async def edit_tournament(tid: int, body: TournamentEdit, db: AsyncSession = Depends(get_db)):
    t = await _get(tid, db)
    data = body.model_dump(exclude_unset=True)
    if t.status in ("completed", "cancelled"):
        raise HTTPException(409, "el torneo ya terminó")
    if t.status == "in_progress" and set(data) - {"swiss_rounds", "round_minutes", "late_reg_until_round", "rules_notes", "top_cut_size"}:
        raise HTTPException(409, "con el torneo en curso solo cambian rondas, minutos, inscripción tardía, corte y notas")
    if data.get("top_cut_size") and data["top_cut_size"] & (data["top_cut_size"] - 1):
        raise HTTPException(422, "el corte debe ser 2, 4, 8, 16…")
    for k, v in data.items():
        setattr(t, k, v)
    await promote_waitlist(db, t)
    await db.commit()
    return _t_dict(t, len(await _rounds(db, tid)))


@router.post("/{tid}/cancel")
async def cancel_tournament(tid: int, db: AsyncSession = Depends(get_db)):
    t = await _get(tid, db)
    if t.status == "completed":
        raise HTTPException(409, "el torneo ya terminó")
    t.status = "cancelled"
    await db.commit()
    return _t_dict(t)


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
    players = await _players(db, tid)
    here = [p for p in players if p.status == "checked_in"]
    if len(here) < 2:
        raise HTTPException(400, "Need at least 2 players")
    t.status = "in_progress"
    if t.kind == "single_elimination":
        if t.pairing_seed is None:
            t.pairing_seed = random.randrange(1, 2**31)
        order = [p.id for p in here]
        random.Random(t.pairing_seed).shuffle(order)
        return await _bracket_round(db, t, 1, swiss.bracket_round1(order), players)
    t.swiss_rounds = t.swiss_rounds or swiss.suggested_rounds(len(here))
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
    swiss_done = sum(1 for r in await _rounds(db, tid) if r.stage == "swiss")
    if cur.stage == "top":
        return await _pair_top(db, t, cur)
    if t.kind == "swiss_top_cut" and t.top_cut_size >= 2 and swiss_done >= (t.swiss_rounds or 0):
        players, st = await _standings(db, t)
        active = {p.id for p in players if p.status == "checked_in"}
        seeded = [r.player for r in st if r.player in active][:t.top_cut_size]
        return await _bracket_round(db, t, swiss_done + 1, swiss.bracket_round1(seeded), players)
    return await _pair_next(db, t)


async def _bracket_round(db, t: Tournament, number: int, pairs: list[tuple[int, int | None]], players) -> dict:
    rnd = TournamentRound(tournament_id=t.id, number=number, stage="top", status="in_progress", started_at=datetime.utcnow(),
                          timer_ends_at=datetime.utcnow() + timedelta(minutes=t.round_minutes))
    db.add(rnd)
    await db.flush()
    for i, (a, b) in enumerate(pairs, 1):
        db.add(TournamentMatch(round_id=rnd.id, table_number=i, player1_id=a, player2_id=b,
                               **({"p1_games": 2, "result": "bye", "reported_at": datetime.utcnow()} if b is None else {})))
    await db.commit()
    names = {pl.id: pl.display_name for pl in players}
    return {"round": number, "stage": "top", "rematches": 0, "pairings": [
        {"table": i, "p1_id": a, "p1_name": names.get(a), "p2_id": b, "p2_name": names.get(b) if b else "BYE", "reported": b is None}
        for i, (a, b) in enumerate(pairs, 1)]}


def _winner(m: TournamentMatch) -> int | None:
    return m.player1_id if m.result in ("p1", "bye") else m.player2_id if m.result == "p2" else None


async def _pair_top(db, t: Tournament, cur: TournamentRound) -> dict:
    winners = [_winner(m) for m in sorted(await _matches(db, [cur.id]), key=lambda m: m.table_number)]
    if len(winners) < 2:
        raise HTTPException(400, "la final ya se jugó; cierra el torneo")
    pairs = [(winners[i], winners[i + 1] if i + 1 < len(winners) else None) for i in range(0, len(winners), 2)]
    return await _bracket_round(db, t, cur.number + 1, pairs, await _players(db, t.id))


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
    if (await db.get(TournamentRound, m.round_id)).stage == "top" and (body.draw or a == b):
        raise HTTPException(422, "en eliminación directa no hay empates: alguien tiene que ganar")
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
async def complete_tournament(tid: int, db: AsyncSession = Depends(get_db), who: Actor = Depends(actor)):
    t = await _get(tid, db)
    players, st = await _standings(db, t)
    names = {p.id: p.display_name for p in players}
    top = [r for r in await _rounds(db, tid) if r.stage == "top"]
    if top:
        bracket = []
        for r in top:
            ms = await _matches(db, [r.id])
            if any(m.result == "pending" for m in ms):
                raise HTTPException(400, "faltan resultados de la eliminación directa")
            bracket.append([(_winner(m), m.player2_id if _winner(m) == m.player1_id else m.player1_id) for m in ms if m.player2_id])
        if len(await _matches(db, [top[-1].id])) != 1:
            raise HTTPException(400, "falta jugar la final")
        order = swiss.final_places([r.player for r in st], bracket)
    else:
        order = [r.player for r in st]
    for place, pid in enumerate(order, 1):
        p = next(x for x in players if x.id == pid)
        p.final_place = place
    t.status, t.completed_at = "completed", datetime.utcnow()
    ev = await db.get(Event, t.event_id)
    if ev:
        ev.status = "completed"
    from app.tournaments import prizes
    attended = await prizes.award_attendance(db, t, who.staff.id if who.staff else None)
    await db.commit()
    rec = {r.player: r for r in st}
    return {"status": "completed", "attendance_awarded": attended, "standings": [{"rank": i, "name": names.get(pid), "wins": rec[pid].wins, "losses": rec[pid].losses,
                                                  "draws": rec[pid].draws, "points": rec[pid].mp} for i, pid in enumerate(order, 1)]}


# ---- round tools: swap, undo pairing, timer, standings CSV ------------------------------------

class Swap(BaseModel):
    player_a: int
    player_b: int


@router.post("/{tid}/rounds/current/swap")
async def swap_players(tid: int, body: Swap, db: AsyncSession = Depends(get_db)):
    """Swap two players between tables (or seats) of the current round, before either match is reported."""
    t = await _get(tid, db)
    if t.status != "in_progress":
        raise HTTPException(400, "Tournament not in progress")
    cur = await _current(db, t)
    ms = await _matches(db, [cur.id])
    ma = next((m for m in ms if body.player_a in (m.player1_id, m.player2_id)), None)
    mb = next((m for m in ms if body.player_b in (m.player1_id, m.player2_id)), None)
    if ma is None or mb is None or ma.id == mb.id:
        raise HTTPException(404, "esos jugadores no están en mesas distintas de esta ronda")
    if ma.result not in ("pending", "bye") or mb.result not in ("pending", "bye"):
        raise HTTPException(409, "una de las mesas ya tiene resultado; deshazlo primero")
    def put(m, old, new):
        if m.player1_id == old:
            m.player1_id = new
        else:
            m.player2_id = new
    put(ma, body.player_a, body.player_b)
    put(mb, body.player_b, body.player_a)
    for m in (ma, mb):   # a bye moved onto a real table (or back) changes its state
        if m.player2_id is None:
            m.result, m.p1_games, m.reported_at = "bye", 2, datetime.utcnow()
        elif m.result == "bye":
            m.result, m.p1_games, m.reported_at = "pending", 0, None
    played = {frozenset((m.player1_id, m.player2_id)) for m in await _matches(db, [r.id for r in await _rounds(db, tid) if r.id != cur.id]) if m.player2_id}
    rematch = any(m.player2_id and frozenset((m.player1_id, m.player2_id)) in played for m in (ma, mb))
    await db.commit()
    return {"swapped": True, "rematch": rematch}


@router.post("/{tid}/rounds/current/undo")
async def undo_pairing(tid: int, db: AsyncSession = Depends(get_db)):
    """Throw away the current round's pairings (no result reported yet) to fix check-ins and pair again."""
    t = await _get(tid, db)
    if t.status != "in_progress":
        raise HTTPException(400, "Tournament not in progress")
    cur = await _current(db, t)
    ms = await _matches(db, [cur.id])
    if any(m.result not in ("pending", "bye") for m in ms):
        raise HTTPException(409, "ya hay resultados en esta ronda; deshazlos primero")
    for m in ms:
        await db.delete(m)
    await db.delete(cur)
    await db.flush()
    rounds = await _rounds(db, tid)
    if rounds:
        rounds[-1].status = "in_progress"
    else:
        t.status = "registration"
    await db.commit()
    return {"undone": cur.number, "status": t.status, "current_round": len(rounds)}


class TimerAction(BaseModel):
    action: str = Field(..., pattern="^(start|pause|resume|add|reset)$")
    minutes: int | None = Field(None, ge=-60, le=120)


def _timer(r: TournamentRound | None, t: Tournament) -> dict:
    now = datetime.utcnow()
    if r is None:
        return {"state": "idle", "remaining_seconds": t.round_minutes * 60, "now": now.isoformat()}
    if r.paused_remaining_seconds is not None:
        return {"state": "paused", "remaining_seconds": r.paused_remaining_seconds, "round": r.number, "now": now.isoformat()}
    if r.timer_ends_at is None:
        return {"state": "idle", "remaining_seconds": t.round_minutes * 60, "round": r.number, "now": now.isoformat()}
    left = int((r.timer_ends_at - now).total_seconds())
    return {"state": "running" if left > 0 else "overtime", "remaining_seconds": left, "ends_at": r.timer_ends_at.isoformat(),
            "round": r.number, "now": now.isoformat()}


@router.get("/{tid}/timer")
async def get_timer(tid: int, db: AsyncSession = Depends(get_db)):
    t = await _get(tid, db)
    rounds = await _rounds(db, tid)
    return _timer(rounds[-1] if rounds and t.status == "in_progress" else None, t)


@router.post("/{tid}/timer")
async def set_timer(tid: int, body: TimerAction, db: AsyncSession = Depends(get_db)):
    t = await _get(tid, db)
    cur = await _current(db, t)
    now = datetime.utcnow()
    left = _timer(cur, t)["remaining_seconds"]
    if body.action in ("start", "reset"):
        cur.timer_ends_at, cur.paused_remaining_seconds = now + timedelta(minutes=body.minutes or t.round_minutes), None
    elif body.action == "pause" and cur.paused_remaining_seconds is None:
        cur.paused_remaining_seconds = max(0, left)
    elif body.action == "resume" and cur.paused_remaining_seconds is not None:
        cur.timer_ends_at, cur.paused_remaining_seconds = now + timedelta(seconds=cur.paused_remaining_seconds), None
    elif body.action == "add":
        extra = timedelta(minutes=body.minutes or 5)
        if cur.paused_remaining_seconds is not None:
            cur.paused_remaining_seconds = max(0, cur.paused_remaining_seconds + int(extra.total_seconds()))
        else:
            cur.timer_ends_at = (cur.timer_ends_at or now) + extra
    await db.commit()
    return _timer(cur, t)


@router.get("/{tid}/standings.csv")
async def standings_csv(tid: int, db: AsyncSession = Depends(get_db)):
    import csv
    import io
    t = await _get(tid, db)
    players, st = await _standings(db, t)
    by = {p.id: p for p in players}
    buf = io.StringIO()
    w = csv.writer(buf)
    w.writerow(["lugar", "jugador", "puntos", "record", "omw%", "gw%", "ogw%", "estado"])
    for r in sorted(st, key=lambda r: (by[r.player].final_place or r.rank)):
        p = by[r.player]
        w.writerow([p.final_place or r.rank, p.display_name, r.mp, f"{r.wins}-{r.losses}-{r.draws}", f"{float(r.omw) * 100:.2f}",
                    f"{float(r.gwp) * 100:.2f}", f"{float(r.ogw) * 100:.2f}", p.status])
    name = "".join(c if c.isalnum() else "-" for c in t.name.lower()).strip("-") or "torneo"
    return Response("\ufeff" + buf.getvalue(), media_type="text/csv; charset=utf-8",
                    headers={"Content-Disposition": f'attachment; filename="{name}-posiciones.csv"'})


async def ensure_tournament(db, ev: Event) -> Tournament:
    """The tournament of a `signup_mode = tournament` event, created on first use (online sign-up or staff)."""
    t = (await db.execute(select(Tournament).where(Tournament.event_id == ev.id))).scalar_one_or_none()
    if t is None:
        if not ev.game_id:
            raise HTTPException(409, "el evento no tiene juego; pídele al staff que lo complete")
        t = Tournament(event_id=ev.id, name=ev.title, game_id=ev.game_id, format=ev.format, kind="swiss", max_players=ev.capacity,
                       entry_fee_cents=ev.entry_fee_cents, status="registration",
                       public_code="".join(secrets.choice(CODE_ALPHABET) for _ in range(6)))
        db.add(t)
        await db.flush()
    return t


# ---- public player page and store screen (E3 R7) --------------------------------------------------

public_router = APIRouter(prefix="/api/v1/public/tournaments", tags=["tournaments"])


def _short(name: str | None) -> str | None:
    """Public pages show "Ana G." rather than a full name."""
    if not name:
        return name
    parts = name.split()
    return parts[0] if len(parts) == 1 else f"{parts[0]} {parts[-1][0]}."


@public_router.get("/{code}")
async def public_tournament(code: str, db: AsyncSession = Depends(get_db)):
    t = (await db.execute(select(Tournament).where(Tournament.public_code == code.upper()))).scalar_one_or_none()
    if t is None or t.status == "cancelled":
        raise HTTPException(404, "no encontramos ese torneo")
    ev = await db.get(Event, t.event_id)
    players = await _players(db, t.id)
    names = {p.id: _short(p.display_name) for p in players}
    rounds = await _rounds(db, t.id)
    cur = rounds[-1] if rounds and t.status == "in_progress" else None
    pairings = []
    if cur:
        for m in sorted(await _matches(db, [cur.id]), key=lambda m: m.table_number):
            pairings.append({"table": m.table_number, "p1": names.get(m.player1_id), "p2": names.get(m.player2_id) if m.player2_id else None,
                             "reported": m.result != "pending",
                             "score": None if m.result in ("pending", "bye") else f"{m.p1_games}-{m.p2_games}" + (f"-{m.draws}" if m.draws else "")})
    if t.status == "completed":
        _, st = await _standings(db, t)
        rec = {r.player: r for r in st}
        standings = [{"rank": p.final_place, "name": names[p.id], "points": rec[p.id].mp if p.id in rec else 0,
                      "record": f"{rec[p.id].wins}-{rec[p.id].losses}-{rec[p.id].draws}" if p.id in rec else "",
                      "omw": round(float(rec[p.id].omw) * 100, 1) if p.id in rec else None}
                     for p in sorted((p for p in players if p.final_place), key=lambda p: p.final_place)]
    else:
        _, st = await _standings(db, t)
        standings = [{"rank": r.rank, "name": names.get(r.player), "points": r.mp, "record": f"{r.wins}-{r.losses}-{r.draws}",
                      "omw": round(float(r.omw) * 100, 1)} for r in st] if rounds else []
    return {"code": t.public_code, "name": t.name, "game_id": t.game_id, "format": t.format, "status": t.status,
            "starts_at": ev.starts_at.isoformat() if ev else None, "event_id": t.event_id,
            "round": cur.number if cur else (rounds[-1].number if rounds else 0), "stage": cur.stage if cur else None,
            "round_complete": bool(cur) and all(p["reported"] for p in pairings),
            "total_rounds": t.swiss_rounds or swiss.suggested_rounds(sum(1 for p in players if p.status in ("checked_in", "dropped")) or 1),
            "players": sum(1 for p in players if p.status in ("registered", "checked_in", "dropped")),
            "timer": _timer(cur, t), "pairings": pairings, "standings": standings}


@router.get("/entries/unpaid")
async def unpaid_entries(db: AsyncSession = Depends(get_db)):
    """POS «Inscripciones»: open tournaments with players who still owe the entry."""
    from app.tournaments import fees
    out = await fees.unpaid_today(db)
    await db.commit()   # entry SKUs created on first use
    return out


@router.get("/{tid}/fees")
async def fee_summary(tid: int, db: AsyncSession = Depends(get_db)):
    from app.tournaments import fees
    out = await fees.summary(db, await _get(tid, db))
    await db.commit()
    return out


class WaiveIn(BaseModel):
    reason: str | None = Field(None, max_length=200)   # None = undo the waiver


@router.post("/{tid}/players/{player_id}/waive")
async def waive_fee(tid: int, player_id: int, body: WaiveIn, db: AsyncSession = Depends(get_db), who: Actor = Depends(actor)):
    from app.tournaments import fees
    p = await db.get(TournamentPlayer, player_id)
    if p is None or p.tournament_id != tid:
        raise HTTPException(404, "player not found")
    try:
        await fees.waive(db, p, body.reason)
    except fees.FeeError as exc:
        raise HTTPException(409, str(exc))
    from app.services.audit import log_action
    await log_action(db, "tournament_player", p.id, "waive" if body.reason is not None else "unwaive", {"reason": body.reason}, actor=who)
    await db.commit()
    return {"payment_status": p.payment_status, "waive_reason": p.waive_reason}


# ---- prizes (E3 R8) ------------------------------------------------------------------------------

class PrizeRuleIn(BaseModel):
    place_from: int = Field(..., ge=1)
    place_to: int | None = Field(None, ge=1)
    basis: str = "fixed"
    credit_cents: int = Field(0, ge=0)
    pct_bp: int | None = Field(None, ge=1, le=10000)
    product_text: str | None = Field(None, max_length=200)


class PrizeRulesIn(BaseModel):
    rules: list[PrizeRuleIn] = Field(default_factory=list, max_length=50)


@router.get("/{tid}/prizes")
async def get_prizes(tid: int, db: AsyncSession = Depends(get_db)):
    from app.tournaments import prizes
    out = await prizes.plan(db, await _get(tid, db))
    await db.commit()
    return out


@router.put("/{tid}/prizes/rules")
async def put_prize_rules(tid: int, body: PrizeRulesIn, db: AsyncSession = Depends(get_db)):
    from app.tournaments import prizes
    t = await _get(tid, db)
    try:
        await prizes.set_rules(db, t, [r.model_dump() for r in body.rules])
    except prizes.PrizeError as exc:
        await db.rollback()
        raise HTTPException(422, str(exc))
    out = await prizes.plan(db, t)
    await db.commit()
    return out


class PayIn(BaseModel):
    skip_player_ids: list[int] = Field(default_factory=list)   # guests: record the prize without crediting it


@router.post("/{tid}/prizes/pay")
async def pay_prizes(tid: int, body: PayIn, db: AsyncSession = Depends(get_db), who: Actor = Depends(actor)):
    from app.services.audit import log_action
    from app.tournaments import prizes
    t = await _get(tid, db)
    try:
        r = await prizes.pay(db, t, set(body.skip_player_ids), who.staff.id if who.staff else None)
    except prizes.PrizeError as exc:
        await db.rollback()
        raise HTTPException(409, str(exc))
    await log_action(db, "tournament", t.id, "prizes_paid", r, actor=who)
    await db.commit()
    return r


class LinkIn(BaseModel):
    customer_id: int


@router.post("/{tid}/players/{player_id}/link")
async def link_player(tid: int, player_id: int, body: LinkIn, db: AsyncSession = Depends(get_db), who: Actor = Depends(actor)):
    """Link a guest to a customer (prizes need one); a finished event then awards the attendance points."""
    from app.models.customer import Customer
    from app.tournaments import prizes
    p = await db.get(TournamentPlayer, player_id)
    c = await db.get(Customer, body.customer_id)
    if p is None or p.tournament_id != tid or c is None or c.anonymized_at is not None:
        raise HTTPException(404, "player or customer not found")
    t = await _get(tid, db)
    dup = (await db.execute(select(TournamentPlayer.id).where(TournamentPlayer.tournament_id == tid,
                                                              TournamentPlayer.customer_id == c.id, TournamentPlayer.id != p.id))).first()
    if dup:
        raise HTTPException(409, f"{c.name} ya está en este torneo")
    p.customer_id = c.id
    if t.status == "completed":
        await prizes.award_attendance(db, t, who.staff.id if who.staff else None)
    await db.commit()
    return {"id": p.id, "customer_id": c.id}


@router.post("/for-event/{eid}")
async def tournament_for_event(eid: int, db: AsyncSession = Depends(get_db)):
    ev = await db.get(Event, eid)
    if ev is None:
        raise HTTPException(404, "event not found")
    t = await ensure_tournament(db, ev)
    await db.commit()
    return _t_dict(t, len(await _rounds(db, t.id)))
