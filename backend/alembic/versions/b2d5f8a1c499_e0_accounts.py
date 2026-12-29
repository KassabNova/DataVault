"""E0 task 6: staff accounts, login methods, set-password links, email outbox.

Moves any customer.hashed_password into a `password` login_method row, then
drops the column. Adds staff_user_id and ip to audit_log.

Revision ID: b2d5f8a1c499
Revises: a1c4e7f2b388
"""
import sqlalchemy as sa
from alembic import op

revision = "b2d5f8a1c499"
down_revision = "a1c4e7f2b388"
branch_labels = None
depends_on = None

ONE_OWNER = "(staff_user_id IS NULL) != (customer_id IS NULL)"


def upgrade():
    op.create_table(
        "staff_user",
        sa.Column("id", sa.Integer, primary_key=True, autoincrement=True),
        sa.Column("email", sa.String, nullable=False, unique=True),
        sa.Column("name", sa.String, nullable=False),
        sa.Column("role", sa.String, nullable=False),
        sa.Column("is_active", sa.Boolean, nullable=False, server_default=sa.true()),
        sa.Column("locale", sa.String, nullable=False, server_default="es"),
        sa.Column("token_version", sa.Integer, nullable=False, server_default="0"),
        sa.Column("last_login_at", sa.DateTime),
        sa.Column("created_at", sa.DateTime, server_default=sa.func.now()),
        sa.CheckConstraint("role IN ('owner', 'employee')", name="ck_staff_user_role"),
    )
    op.create_table(
        "login_method",
        sa.Column("id", sa.Integer, primary_key=True, autoincrement=True),
        sa.Column("staff_user_id", sa.Integer, sa.ForeignKey("staff_user.id")),
        sa.Column("customer_id", sa.Integer, sa.ForeignKey("customer.id")),
        sa.Column("provider", sa.String, nullable=False),
        sa.Column("secret_hash", sa.String),
        sa.Column("provider_subject", sa.String),
        sa.Column("created_at", sa.DateTime, server_default=sa.func.now()),
        sa.Column("last_used_at", sa.DateTime),
        sa.CheckConstraint(ONE_OWNER, name="ck_login_method_one_owner"),
        sa.UniqueConstraint("staff_user_id", "provider"),
        sa.UniqueConstraint("customer_id", "provider"),
        sa.UniqueConstraint("provider", "provider_subject"),
    )
    op.create_table(
        "password_token",
        sa.Column("id", sa.Integer, primary_key=True, autoincrement=True),
        sa.Column("staff_user_id", sa.Integer, sa.ForeignKey("staff_user.id")),
        sa.Column("customer_id", sa.Integer, sa.ForeignKey("customer.id")),
        sa.Column("token_hash", sa.String, nullable=False, unique=True),
        sa.Column("purpose", sa.String, nullable=False),
        sa.Column("expires_at", sa.DateTime, nullable=False),
        sa.Column("used_at", sa.DateTime),
        sa.Column("created_by_staff_id", sa.Integer, sa.ForeignKey("staff_user.id")),
        sa.Column("created_at", sa.DateTime, server_default=sa.func.now()),
        sa.CheckConstraint(ONE_OWNER, name="ck_password_token_one_owner"),
    )
    op.create_table(
        "email_outbox",
        sa.Column("id", sa.Integer, primary_key=True, autoincrement=True),
        sa.Column("to_address", sa.String, nullable=False),
        sa.Column("template", sa.String, nullable=False),
        sa.Column("locale", sa.String, nullable=False),
        sa.Column("status", sa.String, nullable=False),
        sa.Column("error", sa.String),
        sa.Column("created_at", sa.DateTime, server_default=sa.func.now()),
        sa.Column("sent_at", sa.DateTime),
    )
    # Plain ALTERs: several of these tables were created by hand in the
    # proof of concept, which batch rebuilds don't copy cleanly.
    for col, ddl in (("locale", "VARCHAR NOT NULL DEFAULT 'es'"), ("marketing_opt_in", "BOOLEAN NOT NULL DEFAULT 0"),
                     ("token_version", "INTEGER NOT NULL DEFAULT 0"), ("email_verified_at", "DATETIME")):
        op.execute(f"ALTER TABLE customer ADD COLUMN {col} {ddl}")
    op.execute("INSERT INTO login_method (customer_id, provider, secret_hash) "
               "SELECT id, 'password', hashed_password FROM customer WHERE hashed_password IS NOT NULL AND hashed_password != ''")
    op.execute("ALTER TABLE customer DROP COLUMN hashed_password")
    op.execute("ALTER TABLE audit_log ADD COLUMN staff_user_id INTEGER REFERENCES staff_user(id)")
    op.execute("ALTER TABLE audit_log ADD COLUMN ip VARCHAR")


def downgrade():
    op.execute("ALTER TABLE audit_log DROP COLUMN ip")
    op.execute("ALTER TABLE audit_log DROP COLUMN staff_user_id")
    op.execute("ALTER TABLE customer ADD COLUMN hashed_password VARCHAR NOT NULL DEFAULT ''")
    op.execute("UPDATE customer SET hashed_password = COALESCE((SELECT secret_hash FROM login_method lm "
               "WHERE lm.customer_id = customer.id AND lm.provider = 'password'), '')")
    for col in ("email_verified_at", "token_version", "marketing_opt_in", "locale"):
        op.execute(f"ALTER TABLE customer DROP COLUMN {col}")
    for t in ("email_outbox", "password_token", "login_method", "staff_user"):
        op.drop_table(t)
