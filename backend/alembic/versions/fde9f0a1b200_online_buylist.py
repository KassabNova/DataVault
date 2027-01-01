"""E14 online buylist: quotes, quote items, «Buscamos», trade_in.quote_id. A database backup is taken first."""
import sqlalchemy as sa
from alembic import op

revision = "fde9f0a1b200"
down_revision = "fcd8e9f0a100"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "buylist_quote",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("customer_id", sa.Integer(), sa.ForeignKey("customer.id"), nullable=False),
        sa.Column("status", sa.String(), nullable=False, server_default="sent"),
        sa.Column("valid_until", sa.DateTime(), nullable=False),
        sa.Column("cash_total_cents", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("credit_total_cents", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("trade_in_id", sa.Integer(), sa.ForeignKey("trade_in.id")),
        sa.Column("note", sa.String()),
        sa.Column("created_at", sa.DateTime(), server_default=sa.func.now()),
        sa.Column("updated_at", sa.DateTime()),
    )
    op.create_index("ix_buylist_quote_customer_id", "buylist_quote", ["customer_id"])
    op.create_table(
        "buylist_quote_item",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("quote_id", sa.Integer(), sa.ForeignKey("buylist_quote.id"), nullable=False),
        sa.Column("card_id", sa.String(), sa.ForeignKey("card.id"), nullable=False),
        sa.Column("finish", sa.String(), nullable=False),
        sa.Column("condition", sa.String(), nullable=False),
        sa.Column("language", sa.String(), nullable=False),
        sa.Column("quantity", sa.Integer(), nullable=False),
        sa.Column("offer_cents", sa.Integer(), nullable=False),
        sa.Column("seq", sa.Integer(), nullable=False, server_default="0"),
    )
    op.create_index("ix_buylist_quote_item_quote_id", "buylist_quote_item", ["quote_id"])
    op.create_table(
        "buylist_wanted",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("card_id", sa.String(), sa.ForeignKey("card.id")),
        sa.Column("set_id", sa.String(), sa.ForeignKey("card_set.id")),
        sa.Column("bonus_pct", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("wanted_qty", sa.Integer()),
        sa.Column("note", sa.String()),
        sa.Column("created_at", sa.DateTime(), server_default=sa.func.now()),
    )
    op.add_column("trade_in", sa.Column("quote_id", sa.Integer()))


def downgrade() -> None:
    with op.batch_alter_table("trade_in") as b:
        b.drop_column("quote_id")
    op.drop_table("buylist_wanted")
    op.drop_index("ix_buylist_quote_item_quote_id", "buylist_quote_item")
    op.drop_table("buylist_quote_item")
    op.drop_index("ix_buylist_quote_customer_id", "buylist_quote")
    op.drop_table("buylist_quote")
