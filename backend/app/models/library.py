"""E10 Ludoteca: in-store library (never sale inventory)."""
from datetime import date, datetime

from sqlalchemy import Boolean, Date, DateTime, Float, ForeignKey, Integer, String, func
from sqlalchemy.orm import Mapped, mapped_column

from app.database import Base


class LibraryGame(Base):
    __tablename__ = "library_game"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    title: Mapped[str] = mapped_column(String, nullable=False)
    slug: Mapped[str] = mapped_column(String, nullable=False, unique=True)
    cover_url: Mapped[str | None] = mapped_column(String)
    summary: Mapped[str | None] = mapped_column(String)
    description_md: Mapped[str | None] = mapped_column(String)
    players_min: Mapped[int | None] = mapped_column(Integer)
    players_max: Mapped[int | None] = mapped_column(Integer)
    players_best: Mapped[str] = mapped_column(String, nullable=False, default="[]")
    minutes_min: Mapped[int | None] = mapped_column(Integer)
    minutes_max: Mapped[int | None] = mapped_column(Integer)
    age_min: Mapped[int | None] = mapped_column(Integer)
    complexity: Mapped[float | None] = mapped_column(Float)
    text_dependence: Mapped[str | None] = mapped_column(String)
    tags: Mapped[str] = mapped_column(String, nullable=False, default="[]")
    bgg_id: Mapped[int | None] = mapped_column(Integer)
    sale_sku_id: Mapped[int | None] = mapped_column(ForeignKey("sku.id"))
    active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(DateTime, server_default=func.now(), onupdate=func.now())


class LibraryCopy(Base):
    __tablename__ = "library_copy"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    game_id: Mapped[int] = mapped_column(ForeignKey("library_game.id"), nullable=False)
    code: Mapped[str] = mapped_column(String, nullable=False, unique=True)
    language: Mapped[str] = mapped_column(String, nullable=False, default="es")
    edition: Mapped[str | None] = mapped_column(String)
    condition_notes: Mapped[str | None] = mapped_column(String)
    shelf: Mapped[str | None] = mapped_column(String)
    status: Mapped[str] = mapped_column(String, nullable=False, default="available")
    acquired_at: Mapped[date | None] = mapped_column(Date)
    retired_at: Mapped[datetime | None] = mapped_column(DateTime)
    created_at: Mapped[datetime] = mapped_column(DateTime, server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(DateTime, server_default=func.now(), onupdate=func.now())


class LibraryVisit(Base):
    __tablename__ = "library_visit"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    date: Mapped[date] = mapped_column(Date, nullable=False)
    table_label: Mapped[str | None] = mapped_column(String)
    people: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    customer_id: Mapped[int | None] = mapped_column(ForeignKey("customer.id"))
    sale_id: Mapped[int | None] = mapped_column(ForeignKey("sale.id"))
    opened_at: Mapped[datetime] = mapped_column(DateTime, server_default=func.now())
    closed_at: Mapped[datetime | None] = mapped_column(DateTime)
    notes: Mapped[str | None] = mapped_column(String)


class LibraryLoan(Base):
    __tablename__ = "library_loan"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    visit_id: Mapped[int] = mapped_column(ForeignKey("library_visit.id"), nullable=False)
    copy_id: Mapped[int] = mapped_column(ForeignKey("library_copy.id"), nullable=False)
    out_at: Mapped[datetime] = mapped_column(DateTime, server_default=func.now())
    back_at: Mapped[datetime | None] = mapped_column(DateTime)
    returned_complete: Mapped[bool | None] = mapped_column(Boolean)
    return_note: Mapped[str | None] = mapped_column(String)
    staff_user_id: Mapped[int | None] = mapped_column(Integer)


class TableReservation(Base):
    """E12 R2: «Aparta una mesa». A heads-up, not a guarantee; held `table_hold_minutes` (15) after the start.
    When the group arrives, staff opens (or links) a ludoteca visit, so games played and time spent are recorded."""
    __tablename__ = "table_reservation"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    customer_id: Mapped[int] = mapped_column(ForeignKey("customer.id"), nullable=False, index=True)
    day: Mapped[date] = mapped_column(Date, nullable=False, index=True)
    start_time: Mapped[str] = mapped_column(String, nullable=False)       # HH:MM, store time
    hours: Mapped[float] = mapped_column(Float, nullable=False, default=2)
    people: Mapped[int] = mapped_column(Integer, nullable=False, default=2)
    note: Mapped[str | None] = mapped_column(String)                      # what they want to play
    status: Mapped[str] = mapped_column(String, nullable=False, default="booked")  # booked arrived no_show cancelled
    visit_id: Mapped[int | None] = mapped_column(ForeignKey("library_visit.id"))
    created_at: Mapped[datetime] = mapped_column(DateTime, server_default=func.now())
    arrived_at: Mapped[datetime | None] = mapped_column(DateTime)
