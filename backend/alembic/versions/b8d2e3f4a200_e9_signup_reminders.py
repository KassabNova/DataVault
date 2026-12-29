"""E9 task 6: event sign-up reminders.

Revision ID: b8d2e3f4a200
Revises: a7c4e5f6b100
"""
import sqlalchemy as sa
from alembic import op

revision = "b8d2e3f4a200"
down_revision = "a7c4e5f6b100"
branch_labels = None
depends_on = None


def upgrade() -> None:
    with op.batch_alter_table("event_signup") as b:
        b.add_column(sa.Column("reminded_at", sa.DateTime()))


def downgrade() -> None:
    with op.batch_alter_table("event_signup") as b:
        b.drop_column("reminded_at")
