"""E11 task 4: stock alerts («Avísame»). A database backup is taken before migrating."""
import sqlalchemy as sa
from alembic import op

revision = "e8b9c0d1e200"
down_revision = "e7a8b9c0d100"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "stock_alert",
        sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column("customer_id", sa.Integer(), sa.ForeignKey("customer.id"), nullable=False),
        sa.Column("card_id", sa.String(), sa.ForeignKey("card.id"), nullable=False),
        sa.Column("finish", sa.String()),
        sa.Column("print_group", sa.String()),
        sa.Column("game_id", sa.String(), nullable=False),
        sa.Column("max_price_cents", sa.Integer()),
        sa.Column("seen", sa.String()),
        sa.Column("created_at", sa.DateTime(), server_default=sa.func.now()),
        sa.Column("notified_at", sa.DateTime()),
        sa.Column("removed_at", sa.DateTime()),
    )
    op.create_index("ix_stock_alert_customer_id", "stock_alert", ["customer_id"])
    op.create_index("ix_stock_alert_open", "stock_alert", ["notified_at", "removed_at"])


def downgrade() -> None:
    op.drop_table("stock_alert")
