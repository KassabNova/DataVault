from datetime import datetime

from sqlalchemy import DateTime, Float, ForeignKey, Index, Integer, String, UniqueConstraint, func
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database import Base


class Card(Base):
    __tablename__ = "card"

    id: Mapped[str] = mapped_column(String, primary_key=True)
    game_id: Mapped[str] = mapped_column(ForeignKey("game.id"), nullable=False)
    set_id: Mapped[str] = mapped_column(ForeignKey("card_set.id"), nullable=False)
    collector_number: Mapped[str] = mapped_column(String, nullable=False)
    name_en: Mapped[str] = mapped_column(String, nullable=False)
    rarity: Mapped[str | None] = mapped_column(String)
    card_type: Mapped[str | None] = mapped_column(String)
    subtypes: Mapped[str | None] = mapped_column(String)  # JSON array
    colors: Mapped[str | None] = mapped_column(String)  # JSON array
    mana_cost: Mapped[str | None] = mapped_column(String)
    image_url_small: Mapped[str | None] = mapped_column(String)
    image_url_normal: Mapped[str | None] = mapped_column(String)
    image_url_large: Mapped[str | None] = mapped_column(String)
    external_ids: Mapped[str | None] = mapped_column(String)  # JSON
    tcgplayer_id: Mapped[int | None] = mapped_column(Integer)
    tcgplayer_etched_id: Mapped[int | None] = mapped_column(Integer)
    # E11: how the printing looks («Showcase · Textured Foil») and the key that groups every printing of the card
    treatment: Mapped[str | None] = mapped_column(String)
    treatment_tags: Mapped[str | None] = mapped_column(String)  # JSON array, e.g. ["showcase", "textured_foil"]
    print_group: Mapped[str | None] = mapped_column(String)
    # E7: local mirror URLs of the primary front image (thumb ≈ small, normal ≈ normal/large); NULL = not mirrored yet
    local_thumb: Mapped[str | None] = mapped_column(String)
    slug: Mapped[str | None] = mapped_column(String, unique=True)   # readable URL, app/catalog/slugs.py
    cost: Mapped[float | None] = mapped_column(Float)              # E13: the game's main number (app/catalog/attributes.py)
    local_normal: Mapped[str | None] = mapped_column(String)

    @property
    def img_small(self) -> str | None:
        return self.local_thumb or self.image_url_small

    @property
    def img_normal(self) -> str | None:
        return self.local_normal or self.image_url_normal or self.image_url_small

    @property
    def img_large(self) -> str | None:
        return self.local_normal or self.image_url_large or self.image_url_normal or self.image_url_small
    delisted_at: Mapped[datetime | None] = mapped_column(DateTime)
    metadata_: Mapped[str | None] = mapped_column("metadata", String)  # JSON
    created_at: Mapped[datetime] = mapped_column(DateTime, server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(DateTime, server_default=func.now(), onupdate=func.now())

    names: Mapped[list["CardName"]] = relationship(back_populates="card")

    __table_args__ = (UniqueConstraint("game_id", "set_id", "collector_number"),
                      Index("ix_card_print_group", "game_id", "print_group"))


class CardName(Base):
    __tablename__ = "card_name"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    card_id: Mapped[str] = mapped_column(ForeignKey("card.id"), nullable=False)
    locale: Mapped[str] = mapped_column(String, nullable=False)
    name: Mapped[str] = mapped_column(String, nullable=False)

    card: Mapped["Card"] = relationship(back_populates="names")

    __table_args__ = (UniqueConstraint("card_id", "locale"),)


class CardViewDay(Base):
    """E4 R12 signal (b): card detail views per day (shop card page and kiosk lookups)."""
    __tablename__ = "card_view_day"

    card_id: Mapped[str] = mapped_column(String, primary_key=True)
    day: Mapped[str] = mapped_column(String, primary_key=True)     # YYYY-MM-DD (UTC)
    views: Mapped[int] = mapped_column(Integer, nullable=False, default=0)


class CardPopularity(Base):
    """E4 R12: daily popularity score per card and the signals behind it.

    `moves_mask` keeps the last 14 market-data days as bits (bit 0 = latest): 1 when the market price moved by at
    least 2 % that day. `data_date` is the latest market-data day already folded in."""
    __tablename__ = "card_popularity"

    card_id: Mapped[str] = mapped_column(String, primary_key=True)
    game_id: Mapped[str] = mapped_column(String, nullable=False)
    date: Mapped[str] = mapped_column(String, nullable=False)
    score: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    sales_30d: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    views_30d: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    moves_14d: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    moves_mask: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    data_date: Mapped[str | None] = mapped_column(String)

    __table_args__ = (Index("ix_card_popularity_game_score", "game_id", "score"),)
