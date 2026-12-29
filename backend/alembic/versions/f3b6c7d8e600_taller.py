"""E8 task 4b: Taller (3D-printed inserts, organizers and parts) and custom requests.

Revision ID: f3b6c7d8e600
Revises: e2a5b6c7d500
"""
import sqlalchemy as sa
from alembic import op

revision = "f3b6c7d8e600"
down_revision = "e2a5b6c7d500"
branch_labels = None
depends_on = None


def upgrade() -> None:
    conn = op.get_bind()
    if conn.execute(sa.text("SELECT 1 FROM sku_category WHERE id = 'printed_3d'")).first() is None:
        sort = conn.execute(sa.text("SELECT COALESCE(MAX(sort), 0) + 1 FROM sku_category")).scalar()
        conn.execute(sa.text("INSERT INTO sku_category (id, name, default_tax_category_id, tracked_default, sort) "
                             "VALUES ('printed_3d', 'Taller 3D', 'iva16', 1, :s)"), {"s": sort})
    with op.batch_alter_table("sku") as b:
        b.add_column(sa.Column("made_to_order", sa.Boolean(), nullable=False, server_default=sa.false()))
        b.add_column(sa.Column("lead_time_days", sa.Integer()))
        b.add_column(sa.Column("subtype", sa.String()))   # Taller: inserto | organizador | pieza
    op.create_table(
        "taller_request",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("customer_id", sa.Integer(), sa.ForeignKey("customer.id"), nullable=False),
        sa.Column("sku_id", sa.Integer(), sa.ForeignKey("sku.id")),            # catalog item asked for, if any
        sa.Column("game", sa.String()),
        sa.Column("description", sa.String(), nullable=False),
        sa.Column("quantity", sa.Integer(), nullable=False, server_default="1"),
        sa.Column("notes", sa.String()),
        sa.Column("photos", sa.String(), nullable=False, server_default="[]"),  # JSON list of stored file names
        sa.Column("status", sa.String(), nullable=False, server_default="new"),  # new | quoted | accepted | declined | rejected | cancelled
        sa.Column("quote_cents", sa.Integer()),
        sa.Column("lead_time_days", sa.Integer()),
        sa.Column("staff_reply", sa.String()),
        sa.Column("order_id", sa.Integer(), sa.ForeignKey("order.id")),
        sa.Column("created_at", sa.DateTime(), server_default=sa.func.now()),
        sa.Column("updated_at", sa.DateTime(), server_default=sa.func.now()),
    )


def downgrade() -> None:
    op.drop_table("taller_request")
    with op.batch_alter_table("sku") as b:
        b.drop_column("subtype")
        b.drop_column("lead_time_days")
        b.drop_column("made_to_order")
