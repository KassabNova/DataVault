from sqlalchemy import ForeignKey, Integer, String
from sqlalchemy.orm import Mapped, mapped_column

from app.database import Base


class PricingRule(Base):
    __tablename__ = "pricing_rule"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    game_id: Mapped[str | None] = mapped_column(ForeignKey("game.id"))
    rarity: Mapped[str | None] = mapped_column(String)
    card_id: Mapped[str | None] = mapped_column(ForeignKey("card.id"))
    category_id: Mapped[str | None] = mapped_column(String)   # sku_category; NULL = any
    # Basis points: 11500 = x1.15 of market price.
    sell_multiplier_bp: Mapped[int] = mapped_column(Integer, nullable=False, default=11000)
    buy_multiplier_bp: Mapped[int] = mapped_column(Integer, nullable=False, default=6000)
    priority: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
