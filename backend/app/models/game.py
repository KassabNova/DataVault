from datetime import datetime

from sqlalchemy import Boolean, DateTime, ForeignKey, Integer, String, func
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database import Base


class Game(Base):
    __tablename__ = "game"

    id: Mapped[str] = mapped_column(String, primary_key=True)
    name: Mapped[str] = mapped_column(String, nullable=False)
    enabled: Mapped[bool] = mapped_column(Boolean, default=True)
    tcgcsv_category_id: Mapped[int | None] = mapped_column(Integer)
    catalog_source: Mapped[str | None] = mapped_column(String)  # scryfall | tcgcsv | adapter
    price_source: Mapped[str | None] = mapped_column(String)  # scryfall | tcgcsv
    enabled_at: Mapped[datetime | None] = mapped_column(DateTime)
    created_at: Mapped[datetime] = mapped_column(DateTime, server_default=func.now())

    sets: Mapped[list["CardSet"]] = relationship(back_populates="game")


class CardSet(Base):
    __tablename__ = "card_set"

    id: Mapped[str] = mapped_column(String, primary_key=True)
    game_id: Mapped[str] = mapped_column(ForeignKey("game.id"), nullable=False)
    code: Mapped[str] = mapped_column(String, nullable=False)
    name: Mapped[str] = mapped_column(String, nullable=False)
    released_at: Mapped[str | None] = mapped_column(String)
    card_count: Mapped[int | None] = mapped_column(Integer)
    icon_url: Mapped[str | None] = mapped_column(String)
    icon_path: Mapped[str | None] = mapped_column(String)
    # E11: cached set symbol, data/set-icons/<icon_path>.svg
    slug: Mapped[str | None] = mapped_column(String, unique=True)   # E13: <game>/<set>, e.g. mtg/dmu
    tcgcsv_group_id: Mapped[int | None] = mapped_column(Integer)
    abbreviation: Mapped[str | None] = mapped_column(String)
    published_on: Mapped[str | None] = mapped_column(String)
    is_supplemental: Mapped[bool | None] = mapped_column(Boolean)

    game: Mapped["Game"] = relationship(back_populates="sets")
