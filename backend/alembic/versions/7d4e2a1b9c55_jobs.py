"""jobs, job runs and job items (E0 R6)

Revision ID: 7d4e2a1b9c55
Revises: 6c3a1d9e2f40
Create Date: 2026-12-12 07:15:00
"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "7d4e2a1b9c55"
down_revision: Union[str, None] = "6c3a1d9e2f40"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

NOW = sa.text("(CURRENT_TIMESTAMP)")


def upgrade() -> None:
    op.create_table(
        "job",
        sa.Column("name", sa.String(), primary_key=True),
        sa.Column("schedule_kind", sa.String(), nullable=False),   # daily_utc | interval | manual
        sa.Column("schedule_value", sa.String(), nullable=True),   # "21:00" or seconds
        sa.Column("enabled", sa.Boolean(), nullable=False, server_default="1"),
        sa.Column("max_attempts", sa.Integer(), nullable=False, server_default="5"),
        sa.Column("resumable", sa.Boolean(), nullable=False, server_default="1"),
        sa.Column("last_run_id", sa.Integer(), nullable=True),
        sa.Column("updated_at", sa.DateTime(), server_default=NOW, nullable=False),
    )
    op.create_table(
        "job_run",
        sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column("job_name", sa.String(), sa.ForeignKey("job.name"), nullable=False),
        sa.Column("trigger", sa.String(), nullable=False),         # schedule | manual | retry | resume
        sa.Column("retry_of_run_id", sa.Integer(), sa.ForeignKey("job_run.id"), nullable=True),
        sa.Column("status", sa.String(), nullable=False),          # running | succeeded | partial | failed | interrupted | skipped
        sa.Column("started_at", sa.DateTime(), server_default=NOW, nullable=False),
        sa.Column("finished_at", sa.DateTime(), nullable=True),
        sa.Column("items_total", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("items_ok", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("items_failed", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("error", sa.String(), nullable=True),
        sa.Column("summary", sa.String(), nullable=True),          # JSON from the handler
        sa.Column("params", sa.String(), nullable=True),           # JSON
        sa.Column("acknowledged_at", sa.DateTime(), nullable=True),
    )
    op.create_index("ix_job_run_job_started", "job_run", ["job_name", "started_at"])
    op.create_table(
        "job_item",
        sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column("run_id", sa.Integer(), sa.ForeignKey("job_run.id"), nullable=False),
        sa.Column("seq", sa.Integer(), nullable=False),
        sa.Column("key", sa.String(), nullable=False),
        sa.Column("label", sa.String(), nullable=True),
        sa.Column("status", sa.String(), nullable=False),          # pending | running | ok | failed | skipped
        sa.Column("attempts", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("next_attempt_at", sa.DateTime(), nullable=True),
        sa.Column("last_error", sa.String(), nullable=True),
        sa.Column("payload", sa.String(), nullable=True),
        sa.Column("result", sa.String(), nullable=True),
        sa.Column("finished_at", sa.DateTime(), nullable=True),
        sa.UniqueConstraint("run_id", "key"),
    )


def downgrade() -> None:
    op.drop_table("job_item")
    op.drop_index("ix_job_run_job_started", "job_run")
    op.drop_table("job_run")
    op.drop_table("job")
