"""E12 task 1: «Voy a ir» (visit_plan). A database backup is taken before migrating."""
import sqlalchemy as sa
from alembic import op

revision = "eac1d2e3f400"
down_revision = "e9c0d1e2f300"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "visit_plan",
        sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column("customer_id", sa.Integer(), sa.ForeignKey("customer.id"), nullable=False),
        sa.Column("day", sa.String(), nullable=False),
        sa.Column("period", sa.String(), nullable=False),
        sa.Column("created_at", sa.DateTime(), server_default=sa.func.now()),
        sa.UniqueConstraint("customer_id", "day", "period"),
    )
    op.create_index("ix_visit_plan_day", "visit_plan", ["day"])


def downgrade() -> None:
    op.drop_table("visit_plan")
