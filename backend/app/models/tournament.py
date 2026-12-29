"""Tournaments (E3). Records are derived from matches (app.tournaments.swiss)."""
from datetime import datetime

from sqlalchemy import DateTime, ForeignKey, Integer, String, func
from sqlalchemy.orm import Mapped, mapped_column

from app.database import Base


class Tournament(Base):
    __tablename__ = "tournament"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    event_id: Mapped[int] = mapped_column(ForeignKey("event.id"), nullable=False, unique=True)
    name: Mapped[str] = mapped_column(String, nullable=False)
    game_id: Mapped[str] = mapped_column(ForeignKey("game.id"), nullable=False)
    format: Mapped[str | None] = mapped_column(String)
    kind: Mapped[str] = mapped_column(String, nullable=False, default="swiss")
    status: Mapped[str] = mapped_column(String, nullable=False, default="registration")
    max_players: Mapped[int | None] = mapped_column(Integer)
    entry_fee_cents: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    swiss_rounds: Mapped[int | None] = mapped_column(Integer)
    top_cut_size: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    round_minutes: Mapped[int] = mapped_column(Integer, nullable=False, default=50)
    late_reg_until_round: Mapped[int] = mapped_column(Integer, nullable=False, default=2)
    tiebreak_profile: Mapped[str] = mapped_column(String, nullable=False, default="mtr")
    pairing_seed: Mapped[int | None] = mapped_column(Integer)
    public_code: Mapped[str | None] = mapped_column(String, unique=True)
    rules_notes: Mapped[str | None] = mapped_column(String)
    completed_at: Mapped[datetime | None] = mapped_column(DateTime)
    prizes_paid_at: Mapped[datetime | None] = mapped_column(DateTime)
    created_at: Mapped[datetime] = mapped_column(DateTime, server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(DateTime, server_default=func.now(), onupdate=func.now())


class TournamentPlayer(Base):
    __tablename__ = "tournament_player"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    tournament_id: Mapped[int] = mapped_column(ForeignKey("tournament.id"), nullable=False)
    customer_id: Mapped[int | None] = mapped_column(ForeignKey("customer.id"))
    display_name: Mapped[str] = mapped_column(String, nullable=False)
    status: Mapped[str] = mapped_column(String, nullable=False, default="checked_in")
    signed_up_at: Mapped[datetime | None] = mapped_column(DateTime, server_default=func.now())
    checked_in_at: Mapped[datetime | None] = mapped_column(DateTime)
    dropped_after_round: Mapped[int | None] = mapped_column(Integer)
    payment_status: Mapped[str] = mapped_column(String, nullable=False, default="unpaid")
    sale_line_id: Mapped[int | None] = mapped_column(Integer)
    waive_reason: Mapped[str | None] = mapped_column(String)
    final_place: Mapped[int | None] = mapped_column(Integer)
    attendance_awarded_at: Mapped[datetime | None] = mapped_column(DateTime)


class TournamentRound(Base):
    __tablename__ = "tournament_round"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    tournament_id: Mapped[int] = mapped_column(ForeignKey("tournament.id"), nullable=False)
    number: Mapped[int] = mapped_column(Integer, nullable=False)
    stage: Mapped[str] = mapped_column(String, nullable=False, default="swiss")
    status: Mapped[str] = mapped_column(String, nullable=False, default="paired")
    started_at: Mapped[datetime | None] = mapped_column(DateTime)
    timer_ends_at: Mapped[datetime | None] = mapped_column(DateTime)
    paused_remaining_seconds: Mapped[int | None] = mapped_column(Integer)


class TournamentMatch(Base):
    __tablename__ = "tournament_match"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    round_id: Mapped[int] = mapped_column(ForeignKey("tournament_round.id"), nullable=False)
    table_number: Mapped[int] = mapped_column(Integer, nullable=False)
    player1_id: Mapped[int] = mapped_column(ForeignKey("tournament_player.id"), nullable=False)
    player2_id: Mapped[int | None] = mapped_column(ForeignKey("tournament_player.id"))
    p1_games: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    p2_games: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    draws: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    result: Mapped[str] = mapped_column(String, nullable=False, default="pending")
    reported_at: Mapped[datetime | None] = mapped_column(DateTime)
    reported_by: Mapped[int | None] = mapped_column(Integer)


class PrizeRule(Base):
    __tablename__ = "prize_rule"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    tournament_id: Mapped[int] = mapped_column(ForeignKey("tournament.id"), nullable=False)
    place_from: Mapped[int] = mapped_column(Integer, nullable=False)
    place_to: Mapped[int] = mapped_column(Integer, nullable=False)
    basis: Mapped[str] = mapped_column(String, nullable=False, default="fixed")
    credit_cents: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    pct_bp: Mapped[int | None] = mapped_column(Integer)
    product_text: Mapped[str | None] = mapped_column(String)


class TournamentPrize(Base):
    __tablename__ = "tournament_prize"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    tournament_id: Mapped[int] = mapped_column(ForeignKey("tournament.id"), nullable=False)
    player_id: Mapped[int] = mapped_column(ForeignKey("tournament_player.id"), nullable=False)
    place: Mapped[int] = mapped_column(Integer, nullable=False)
    credit_cents: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    product_text: Mapped[str | None] = mapped_column(String)
    ledger_entry_id: Mapped[int | None] = mapped_column(Integer)
    paid_at: Mapped[datetime | None] = mapped_column(DateTime)
