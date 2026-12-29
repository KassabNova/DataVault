"""Shop category for paints, brushes and hobby supplies.

Revision ID: e2a5b6c7d500
Revises: d1f4a5b6c400
"""
import sqlalchemy as sa
from alembic import op

revision = "e2a5b6c7d500"
down_revision = "d1f4a5b6c400"
branch_labels = None
depends_on = None


def upgrade() -> None:
    conn = op.get_bind()
    if conn.execute(sa.text("SELECT 1 FROM sku_category WHERE id = 'hobby'")).first() is None:
        sort = conn.execute(sa.text("SELECT COALESCE(MAX(sort), 0) + 1 FROM sku_category")).scalar()
        conn.execute(sa.text("INSERT INTO sku_category (id, name, default_tax_category_id, tracked_default, sort) "
                             "VALUES ('hobby', 'Pintura y hobby', 'iva16', 1, :s)"), {"s": sort})


def downgrade() -> None:
    op.get_bind().execute(sa.text("DELETE FROM sku_category WHERE id = 'hobby' AND NOT EXISTS "
                                  "(SELECT 1 FROM sku WHERE category_id = 'hobby')"))
