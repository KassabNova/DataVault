"""E6 task 3: trade-in drafts and offers, buylist exclusions.

Revision ID: d4f1b2c3e700
Revises: c3e9a1d4f600
"""
import sqlalchemy as sa
from alembic import op

revision = "d4f1b2c3e700"
down_revision = "c3e9a1d4f600"
branch_labels = None
depends_on = None


def upgrade() -> None:
    with op.batch_alter_table("trade_in") as b:
        b.add_column(sa.Column("status", sa.String(), nullable=False, server_default="accepted"))
        b.add_column(sa.Column("cash_offer_cents", sa.Integer(), nullable=False, server_default="0"))
        b.add_column(sa.Column("credit_offer_cents", sa.Integer(), nullable=False, server_default="0"))
        b.add_column(sa.Column("shift_id", sa.Integer(), sa.ForeignKey("shift.id", name="fk_trade_in_shift"), nullable=True))
        b.add_column(sa.Column("cash_movement_id", sa.Integer(), nullable=True))
        b.add_column(sa.Column("payout_reference", sa.String(), nullable=True))
        b.add_column(sa.Column("seller_name", sa.String(), nullable=True))
        b.add_column(sa.Column("updated_at", sa.DateTime(), nullable=True))
        b.add_column(sa.Column("accepted_at", sa.DateTime(), nullable=True))
        b.add_column(sa.Column("accepted_by", sa.Integer(), nullable=True))
    with op.batch_alter_table("trade_in_item") as b:
        b.add_column(sa.Column("seq", sa.Integer(), nullable=False, server_default="0"))
        b.add_column(sa.Column("market_cents", sa.Integer(), nullable=True))
        b.add_column(sa.Column("suggested_cents", sa.Integer(), nullable=False, server_default="0"))
        b.add_column(sa.Column("flagged", sa.Boolean(), nullable=False, server_default=sa.false()))
        b.add_column(sa.Column("excluded_reason", sa.String(), nullable=True))
    op.create_index("ix_trade_in_status", "trade_in", ["status"])
    op.create_table(
        "buylist_exclusion",
        sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column("game_id", sa.String(), sa.ForeignKey("game.id"), nullable=True),
        sa.Column("card_id", sa.String(), sa.ForeignKey("card.id"), nullable=True),
        sa.Column("reason", sa.String(), nullable=False),
        sa.Column("created_at", sa.DateTime(), server_default=sa.func.now()),
        sa.CheckConstraint("(game_id IS NULL) != (card_id IS NULL)", name="ck_buylist_exclusion_one_target"),
    )


def downgrade() -> None:
    op.drop_table("buylist_exclusion")
    op.drop_index("ix_trade_in_status", "trade_in")
    with op.batch_alter_table("trade_in_item") as b:
        for c in ("excluded_reason", "flagged", "suggested_cents", "market_cents", "seq"):
            b.drop_column(c)
    with op.batch_alter_table("trade_in") as b:
        b.drop_constraint("fk_trade_in_shift", type_="foreignkey")
        for c in ("accepted_by", "accepted_at", "updated_at", "seller_name", "payout_reference", "cash_movement_id",
                  "shift_id", "credit_offer_cents", "cash_offer_cents", "status"):
            b.drop_column(c)
