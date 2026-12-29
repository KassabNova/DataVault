"""E2 task 2: customer profile and balances, ledger, marketing sends, sale points.

Revision ID: f6b3d4e5a900
Revises: e5a2c3d4f800
"""
import secrets

import sqlalchemy as sa
from alembic import op

revision = "f6b3d4e5a900"
down_revision = "e5a2c3d4f800"
branch_labels = None
depends_on = None

ALPHABET = "23456789ABCDEFGHJKMNPQRSTUVWXYZ"


def upgrade() -> None:
    with op.batch_alter_table("customer", recreate="always") as b:
        b.add_column(sa.Column("code", sa.String(), nullable=True))
        b.add_column(sa.Column("birthday_month", sa.Integer(), nullable=True))
        b.add_column(sa.Column("birthday_day", sa.Integer(), nullable=True))
        b.add_column(sa.Column("privacy_accepted_at", sa.DateTime(), nullable=True))
        b.add_column(sa.Column("terms_version_accepted", sa.String(), nullable=True))
        b.add_column(sa.Column("notes", sa.String(), nullable=True))
        b.add_column(sa.Column("credit_balance_cents", sa.Integer(), nullable=False, server_default="0"))
        b.add_column(sa.Column("points_balance_cents", sa.Integer(), nullable=False, server_default="0"))
        b.add_column(sa.Column("last_activity_at", sa.DateTime(), nullable=True))
        b.add_column(sa.Column("reengagement_step", sa.Integer(), nullable=True))
        b.add_column(sa.Column("reengagement_since", sa.DateTime(), nullable=True))
        b.add_column(sa.Column("last_birthday_award_year", sa.Integer(), nullable=True))
        b.add_column(sa.Column("anonymized_at", sa.DateTime(), nullable=True))
        b.create_check_constraint("ck_customer_credit_nonnegative", "credit_balance_cents >= 0")
    conn = op.get_bind()
    used = set()
    for (cid,) in conn.execute(sa.text("SELECT id FROM customer")).all():
        code = None
        while code is None or code in used:
            code = "".join(secrets.choice(ALPHABET) for _ in range(5))
        used.add(code)
        conn.execute(sa.text("UPDATE customer SET code = :c WHERE id = :i"), {"c": code, "i": cid})
    op.create_index("ux_customer_code", "customer", ["code"], unique=True)
    op.create_index("ux_customer_phone", "customer", ["phone"], unique=True, sqlite_where=sa.text("phone IS NOT NULL"))

    op.create_table(
        "ledger_entry",
        sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column("customer_id", sa.Integer(), sa.ForeignKey("customer.id"), nullable=False),
        sa.Column("account", sa.String(), nullable=False),  # credit | points
        sa.Column("delta_cents", sa.Integer(), nullable=False),
        sa.Column("balance_after_cents", sa.Integer(), nullable=False),
        sa.Column("reason", sa.String(), nullable=False),
        sa.Column("ref_type", sa.String()), sa.Column("ref_id", sa.Integer()),
        sa.Column("reverses_entry_id", sa.Integer(), sa.ForeignKey("ledger_entry.id")),
        sa.Column("staff_user_id", sa.Integer()), sa.Column("note", sa.String()),
        sa.Column("created_at", sa.DateTime(), server_default=sa.func.now()),
        sa.CheckConstraint("account IN ('credit', 'points')", name="ck_ledger_account"),
        sa.CheckConstraint("delta_cents != 0", name="ck_ledger_nonzero"),
    )
    op.create_index("ix_ledger_customer", "ledger_entry", ["customer_id", "account", "id"])
    op.create_index("ix_ledger_ref", "ledger_entry", ["ref_type", "ref_id"])
    op.create_table(
        "marketing_send",
        sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column("customer_id", sa.Integer(), sa.ForeignKey("customer.id"), nullable=False),
        sa.Column("kind", sa.String(), nullable=False),
        sa.Column("step_days", sa.Integer(), nullable=False),
        sa.Column("activity_since", sa.DateTime(), nullable=False),
        sa.Column("outbox_id", sa.Integer()),
        sa.Column("created_at", sa.DateTime(), server_default=sa.func.now()),
        sa.UniqueConstraint("customer_id", "kind", "step_days", "activity_since", name="uq_marketing_send"),
    )
    with op.batch_alter_table("sale") as b:
        b.add_column(sa.Column("points_earned_cents", sa.Integer(), nullable=False, server_default="0"))
        b.add_column(sa.Column("points_redeemed_cents", sa.Integer(), nullable=False, server_default="0"))
    with op.batch_alter_table("sale_line") as b:
        b.add_column(sa.Column("points_earned_cents", sa.Integer(), nullable=False, server_default="0"))


def downgrade() -> None:
    with op.batch_alter_table("sale_line") as b:
        b.drop_column("points_earned_cents")
    with op.batch_alter_table("sale") as b:
        b.drop_column("points_redeemed_cents")
        b.drop_column("points_earned_cents")
    op.drop_table("marketing_send")
    op.drop_index("ix_ledger_ref", "ledger_entry")
    op.drop_index("ix_ledger_customer", "ledger_entry")
    op.drop_table("ledger_entry")
    op.drop_index("ux_customer_phone", "customer")
    op.drop_index("ux_customer_code", "customer")
    with op.batch_alter_table("customer", recreate="always") as b:
        b.drop_constraint("ck_customer_credit_nonnegative", type_="check")
        for c in ("anonymized_at", "last_birthday_award_year", "reengagement_since", "reengagement_step", "last_activity_at",
                  "points_balance_cents", "credit_balance_cents", "notes", "terms_version_accepted", "privacy_accepted_at",
                  "birthday_day", "birthday_month", "code"):
            b.drop_column(c)
