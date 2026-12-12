"""create tables that were added outside migrations

Revision ID: 3d1e7a9b4c20
Revises: c2c3ea2ec7b6
Create Date: 2026-12-12 05:20:00

audit_log, tournament, tournament_player, tournament_round and card_hash were
created by hand on the original database, so a fresh `alembic upgrade head` did
not create them and tournaments, the audit log and card scanning failed on new
installs. The DDL below matches the original database, and every statement uses
IF NOT EXISTS, so this migration is a no-op on databases that already have them.
"""
from typing import Sequence, Union

from alembic import op

revision: str = "3d1e7a9b4c20"
down_revision: Union[str, None] = "c2c3ea2ec7b6"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

STATEMENTS = [
    """CREATE TABLE IF NOT EXISTS audit_log (
    id INTEGER PRIMARY KEY AUTOINCREMENT, entity_type VARCHAR NOT NULL, entity_id INTEGER NOT NULL,
    action VARCHAR NOT NULL, changes VARCHAR, user VARCHAR DEFAULT 'staff', created_at DATETIME DEFAULT CURRENT_TIMESTAMP
)""",
    """CREATE TABLE IF NOT EXISTS tournament (
    id INTEGER PRIMARY KEY AUTOINCREMENT, name VARCHAR NOT NULL, game_id VARCHAR NOT NULL REFERENCES game(id),
    format VARCHAR, status VARCHAR DEFAULT 'registration', max_players INTEGER, entry_fee REAL DEFAULT 0,
    current_round INTEGER DEFAULT 0, created_at DATETIME DEFAULT CURRENT_TIMESTAMP
)""",
    """CREATE TABLE IF NOT EXISTS tournament_player (
    id INTEGER PRIMARY KEY AUTOINCREMENT, tournament_id INTEGER NOT NULL REFERENCES tournament(id),
    name VARCHAR NOT NULL, wins INTEGER DEFAULT 0, losses INTEGER DEFAULT 0, draws INTEGER DEFAULT 0, dropped INTEGER DEFAULT 0
)""",
    """CREATE TABLE IF NOT EXISTS tournament_round (
    id INTEGER PRIMARY KEY AUTOINCREMENT, tournament_id INTEGER NOT NULL REFERENCES tournament(id),
    round_number INTEGER NOT NULL, pairings VARCHAR
)""",
    """CREATE TABLE IF NOT EXISTS card_hash (
    card_id TEXT PRIMARY KEY REFERENCES card(id),
    phash INTEGER NOT NULL,
    phash16 BLOB
)""",
    "CREATE INDEX IF NOT EXISTS idx_card_hash_phash ON card_hash(phash)",
]


def upgrade() -> None:
    for sql in STATEMENTS:
        op.execute(sql)


def downgrade() -> None:
    # Intentionally does nothing. On the original database these tables existed
    # before this migration, so dropping them would delete tournaments, the audit
    # trail and ~100K computed card hashes. Re-running upgrade() is safe because
    # every statement uses IF NOT EXISTS.
    pass
