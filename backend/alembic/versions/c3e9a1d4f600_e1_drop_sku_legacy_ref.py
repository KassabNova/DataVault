"""E1 task 11: drop sku.legacy_ref.

The switch-over deleted the proof-of-concept stock instead of migrating it
(E1 R2), so nothing ever pointed a SKU at an old inventory_item or product.

Revision ID: c3e9a1d4f600
Revises: b2d5f8a1c499
"""
import sqlalchemy as sa
from alembic import op

revision = "c3e9a1d4f600"
down_revision = "b2d5f8a1c499"
branch_labels = None
depends_on = None


def upgrade() -> None:
    with op.batch_alter_table("sku", recreate="always") as batch:
        batch.drop_column("legacy_ref")


def downgrade() -> None:
    with op.batch_alter_table("sku", recreate="always") as batch:
        batch.add_column(sa.Column("legacy_ref", sa.String(), nullable=True))
        batch.create_unique_constraint("uq_sku_legacy_ref", ["legacy_ref"])
