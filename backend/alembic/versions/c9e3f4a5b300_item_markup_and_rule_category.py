"""Per-item price basis and markup; pricing rules by product category.

Revision ID: c9e3f4a5b300
Revises: b8d2e3f4a200
"""
import sqlalchemy as sa
from alembic import op

revision = "c9e3f4a5b300"
down_revision = "b8d2e3f4a200"
branch_labels = None
depends_on = None


def upgrade() -> None:
    with op.batch_alter_table("sku") as b:
        b.add_column(sa.Column("price_basis", sa.String()))   # market | cost; NULL = market when there is one
        b.add_column(sa.Column("markup_bp", sa.Integer()))    # NULL = the pricing rule / setting
    with op.batch_alter_table("pricing_rule") as b:
        b.add_column(sa.Column("category_id", sa.String()))   # NULL = any category


def downgrade() -> None:
    with op.batch_alter_table("pricing_rule") as b:
        b.drop_column("category_id")
    with op.batch_alter_table("sku") as b:
        b.drop_column("markup_bp")
        b.drop_column("price_basis")
