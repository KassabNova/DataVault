from datetime import datetime

from sqlalchemy import Boolean, DateTime, ForeignKey, Integer, String, func
from sqlalchemy.orm import Mapped, mapped_column

from app.database import Base


class CatalogProduct(Base):
    """A TCGplayer sealed product (E4 R7). Stock lives in SKUs (E1)."""

    __tablename__ = "catalog_product"

    id: Mapped[str] = mapped_column(String, primary_key=True)  # tcg:<productId>
    tcgplayer_id: Mapped[int] = mapped_column(Integer, nullable=False, unique=True)
    game_id: Mapped[str] = mapped_column(ForeignKey("game.id"), nullable=False)
    set_id: Mapped[str | None] = mapped_column(ForeignKey("card_set.id"))
    name: Mapped[str] = mapped_column(String, nullable=False)
    clean_name: Mapped[str | None] = mapped_column(String)
    product_type: Mapped[str] = mapped_column(String, nullable=False, default="unclassified")
    product_type_override: Mapped[str | None] = mapped_column(String)
    upc: Mapped[str | None] = mapped_column(String)
    image_url: Mapped[str | None] = mapped_column(String)
    local_image: Mapped[str | None] = mapped_column(String)   # E7: mirrored «normal» variant; NULL = not mirrored

    @property
    def img(self) -> str | None:
        return self.local_image or self.image_url
    tcgplayer_url: Mapped[str | None] = mapped_column(String)
    modified_on: Mapped[str | None] = mapped_column(String)
    delisted_at: Mapped[datetime | None] = mapped_column(DateTime)
    created_at: Mapped[datetime] = mapped_column(DateTime, server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(DateTime, server_default=func.now(), onupdate=func.now())

    @property
    def effective_type(self) -> str:
        return self.product_type_override or self.product_type


class CurrentPrice(Base):
    """Current prices only (D5): 8 values per subject, finish and source, USD cents."""

    __tablename__ = "current_price"

    subject_type: Mapped[str] = mapped_column(String, primary_key=True)  # card | product
    subject_id: Mapped[str] = mapped_column(String, primary_key=True)
    finish: Mapped[str] = mapped_column(String, primary_key=True)  # normal | foil | etched | none
    source: Mapped[str] = mapped_column(String, primary_key=True)  # tcgcsv | scryfall
    finish_label: Mapped[str | None] = mapped_column(String)
    low_cents: Mapped[int | None] = mapped_column(Integer)
    mid_cents: Mapped[int | None] = mapped_column(Integer)
    high_cents: Mapped[int | None] = mapped_column(Integer)
    market_cents: Mapped[int | None] = mapped_column(Integer)
    prev_low_cents: Mapped[int | None] = mapped_column(Integer)
    prev_mid_cents: Mapped[int | None] = mapped_column(Integer)
    prev_high_cents: Mapped[int | None] = mapped_column(Integer)
    prev_market_cents: Mapped[int | None] = mapped_column(Integer)
    currency: Mapped[str] = mapped_column(String, nullable=False, default="USD")
    fetched_at: Mapped[datetime] = mapped_column(DateTime, nullable=False)
    prev_fetched_at: Mapped[datetime | None] = mapped_column(DateTime)
    data_date: Mapped[str | None] = mapped_column(String)
    tcgcsv_group_id: Mapped[int | None] = mapped_column(Integer)
    stale: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)


class TcgcsvFile(Base):
    __tablename__ = "tcgcsv_file"

    game_id: Mapped[str] = mapped_column(ForeignKey("game.id"), primary_key=True)
    group_id: Mapped[int] = mapped_column(Integer, primary_key=True)  # 0 = Groups.csv
    url: Mapped[str] = mapped_column(String, nullable=False)
    last_status: Mapped[str | None] = mapped_column(String)
    last_ok_at: Mapped[datetime | None] = mapped_column(DateTime)
    last_ok_sha256: Mapped[str | None] = mapped_column(String)
    last_ok_rows: Mapped[int | None] = mapped_column(Integer)
    last_ok_bytes: Mapped[int | None] = mapped_column(Integer)
    last_error: Mapped[str | None] = mapped_column(String)
    last_http_status: Mapped[int | None] = mapped_column(Integer)
    data_date: Mapped[str | None] = mapped_column(String)
    updated_at: Mapped[datetime] = mapped_column(DateTime, server_default=func.now(), onupdate=func.now())


class TcgcsvUnmatched(Base):
    """A TCGCSV single of a game whose catalog comes from elsewhere (MTG: Scryfall) with no card holding its TCGplayer
    product id, so its price goes nowhere. Staff can review them on /catalogo/emparejar: match one to a card
    (the card gets the id; Scryfall syncs keep it) or ignore it. `kind` sorts out what is almost never sold."""
    __tablename__ = "tcgcsv_unmatched"

    tcgplayer_id: Mapped[int] = mapped_column(Integer, primary_key=True)
    game_id: Mapped[str] = mapped_column(String, nullable=False, index=True)
    group_id: Mapped[int] = mapped_column(Integer, nullable=False, index=True)
    set_id: Mapped[str | None] = mapped_column(String)            # the card_set linked to the group, if any
    name: Mapped[str] = mapped_column(String, nullable=False)
    number: Mapped[str | None] = mapped_column(String)
    rarity: Mapped[str | None] = mapped_column(String)
    image_url: Mapped[str | None] = mapped_column(String)
    kind: Mapped[str] = mapped_column(String, nullable=False)     # other | art | token | helper | no_number
    status: Mapped[str] = mapped_column(String, nullable=False, default="open")   # open | ignored | matched
    card_id: Mapped[str | None] = mapped_column(String)           # when matched
    etched: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    decided_by: Mapped[str | None] = mapped_column(String)
    decided_at: Mapped[datetime | None] = mapped_column(DateTime)
    last_seen: Mapped[datetime] = mapped_column(DateTime, nullable=False)
