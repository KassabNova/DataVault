"""E12 task 2: table reservations (heads-up, linked to ludoteca visits). A database backup is taken first."""
import sqlalchemy as sa
from alembic import op

revision = "efa5b6c7d800"
down_revision = "edf4a5b6c700"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "table_reservation",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("customer_id", sa.Integer(), sa.ForeignKey("customer.id"), nullable=False),
        sa.Column("day", sa.Date(), nullable=False),
        sa.Column("start_time", sa.String(), nullable=False),
        sa.Column("hours", sa.Float(), nullable=False, server_default="2"),
        sa.Column("people", sa.Integer(), nullable=False, server_default="2"),
        sa.Column("note", sa.String()),
        sa.Column("status", sa.String(), nullable=False, server_default="booked"),
        sa.Column("visit_id", sa.Integer(), sa.ForeignKey("library_visit.id")),
        sa.Column("created_at", sa.DateTime(), server_default=sa.func.now()),
        sa.Column("arrived_at", sa.DateTime()),
    )
    op.create_index("ix_table_reservation_customer_id", "table_reservation", ["customer_id"])
    op.create_index("ix_table_reservation_day", "table_reservation", ["day"])


def downgrade() -> None:
    op.drop_table("table_reservation")
