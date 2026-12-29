"""Events calendar (E9). Times are naive UTC; shown in America/Mexico_City."""
from datetime import date, datetime

from sqlalchemy import Boolean, Date, DateTime, ForeignKey, Integer, String, func
from sqlalchemy.orm import Mapped, mapped_column

from app.database import Base


class _Template:
    kind: Mapped[str] = mapped_column(String, nullable=False, default="tournament")
    game_id: Mapped[str | None] = mapped_column(ForeignKey("game.id"))
    title: Mapped[str] = mapped_column(String, nullable=False)
    format: Mapped[str | None] = mapped_column(String)
    capacity: Mapped[int | None] = mapped_column(Integer)
    entry_fee_cents: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    space_id: Mapped[int | None] = mapped_column(ForeignKey("event_space.id"))
    summary: Mapped[str | None] = mapped_column(String)
    description_md: Mapped[str | None] = mapped_column(String)
    prizes_text: Mapped[str | None] = mapped_column(String)
    cover_url: Mapped[str | None] = mapped_column(String)
    signup_mode: Mapped[str] = mapped_column(String, nullable=False, default="tournament")
    visibility: Mapped[str] = mapped_column(String, nullable=False, default="public")
    created_at: Mapped[datetime] = mapped_column(DateTime, server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(DateTime, server_default=func.now(), onupdate=func.now())


class EventSpace(Base):
    __tablename__ = "event_space"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    name: Mapped[str] = mapped_column(String, nullable=False)
    capacity: Mapped[int] = mapped_column(Integer, nullable=False)
    description: Mapped[str | None] = mapped_column(String)
    photo_url: Mapped[str | None] = mapped_column(String)
    private_bookable: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    parent_id: Mapped[int | None] = mapped_column(ForeignKey("event_space.id"))
    sort: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)


class EventSeries(_Template, Base):
    __tablename__ = "event_series"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    rule: Mapped[str] = mapped_column(String, nullable=False, default="weekly")
    interval: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    weekday: Mapped[int] = mapped_column(Integer, nullable=False)
    nth: Mapped[int | None] = mapped_column(Integer)
    start_time: Mapped[str] = mapped_column(String, nullable=False)
    duration_minutes: Mapped[int] = mapped_column(Integer, nullable=False, default=240)
    starts_on: Mapped[date | None] = mapped_column(Date)
    ends_on: Mapped[date | None] = mapped_column(Date)
    generate_weeks: Mapped[int] = mapped_column(Integer, nullable=False, default=8)
    active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)


class Event(_Template, Base):
    __tablename__ = "event"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    series_id: Mapped[int | None] = mapped_column(ForeignKey("event_series.id"))
    starts_at: Mapped[datetime] = mapped_column(DateTime, nullable=False)
    ends_at: Mapped[datetime] = mapped_column(DateTime, nullable=False)
    status: Mapped[str] = mapped_column(String, nullable=False, default="scheduled")
    entry_sku_id: Mapped[int | None] = mapped_column(ForeignKey("sku.id"))
    edited_by_hand: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    source: Mapped[str] = mapped_column(String, nullable=False, default="local")
    external_id: Mapped[str | None] = mapped_column(String)
    external_locked_fields: Mapped[str | None] = mapped_column(String)
    created_by: Mapped[int | None] = mapped_column(Integer)


class EventSignup(Base):
    __tablename__ = "event_signup"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    event_id: Mapped[int] = mapped_column(ForeignKey("event.id"), nullable=False)
    customer_id: Mapped[int | None] = mapped_column(ForeignKey("customer.id"))
    guest_name: Mapped[str | None] = mapped_column(String)
    status: Mapped[str] = mapped_column(String, nullable=False, default="signed_up")
    reminded_at: Mapped[datetime | None] = mapped_column(DateTime)
    created_at: Mapped[datetime] = mapped_column(DateTime, server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(DateTime, server_default=func.now(), onupdate=func.now())


class ExternalEvent(Base):
    __tablename__ = "external_event"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    source: Mapped[str] = mapped_column(String, nullable=False)
    external_id: Mapped[str] = mapped_column(String, nullable=False)
    payload: Mapped[str] = mapped_column(String, nullable=False)
    hash: Mapped[str] = mapped_column(String, nullable=False)
    first_seen_at: Mapped[datetime | None] = mapped_column(DateTime)
    last_seen_at: Mapped[datetime | None] = mapped_column(DateTime)
    gone_at: Mapped[datetime | None] = mapped_column(DateTime)
    missing_runs: Mapped[int | None] = mapped_column(Integer, default=0)


class PrivateEventRequest(Base):
    __tablename__ = "private_event_request"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    customer_id: Mapped[int | None] = mapped_column(ForeignKey("customer.id"))
    contact_name: Mapped[str] = mapped_column(String, nullable=False)
    contact_email: Mapped[str] = mapped_column(String, nullable=False)
    contact_phone: Mapped[str | None] = mapped_column(String)
    date: Mapped[date] = mapped_column(Date, nullable=False)
    start_time: Mapped[str] = mapped_column(String, nullable=False)
    hours: Mapped[int] = mapped_column(Integer, nullable=False)
    people: Mapped[int] = mapped_column(Integer, nullable=False)
    space_id: Mapped[int | None] = mapped_column(ForeignKey("event_space.id"))
    occasion: Mapped[str | None] = mapped_column(String)
    notes: Mapped[str | None] = mapped_column(String)
    status: Mapped[str] = mapped_column(String, nullable=False, default="new")
    staff_reply: Mapped[str | None] = mapped_column(String)
    event_id: Mapped[int | None] = mapped_column(ForeignKey("event.id"))
    created_at: Mapped[datetime] = mapped_column(DateTime, server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(DateTime, server_default=func.now(), onupdate=func.now())
