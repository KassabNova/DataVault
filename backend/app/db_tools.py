"""SQLite maintenance helpers: consistent backups and foreign-key orphan reports.

Plain sqlite3 (pysqlite3 when installed) so they work from Alembic, scripts and
tests without the async engine.
"""
from __future__ import annotations

import datetime as dt
from dataclasses import dataclass
from pathlib import Path

try:
    import pysqlite3 as sqlite3  # bundled SQLite with FTS5
except ImportError:  # pragma: no cover
    import sqlite3  # type: ignore[no-redef]

DEFAULT_KEEP = 10
BACKUP_GLOB = "store-*.db"


def backup_database(db_path: Path, label: str, backup_dir: Path | None = None, keep: int = DEFAULT_KEEP) -> Path:
    """Copy `db_path` with SQLite's online backup API.

    Unlike `cp`, this is safe while the app is running and includes data still
    in the WAL file. Keeps the newest `keep` backups in `backup_dir` and deletes
    older ones.
    """
    db_path = Path(db_path)
    backup_dir = Path(backup_dir) if backup_dir else db_path.parent / "backups"
    backup_dir.mkdir(parents=True, exist_ok=True)
    stamp = dt.datetime.now(dt.timezone.utc).strftime("%Y%m%dT%H%M%S%fZ")
    target = backup_dir / f"store-{label}-{stamp}.db"

    src = sqlite3.connect(str(db_path))
    dst = sqlite3.connect(str(target))
    try:
        src.backup(dst)
    finally:
        dst.close()
        src.close()

    _prune(backup_dir, keep)
    return target


def _prune(backup_dir: Path, keep: int) -> None:
    backups = sorted(backup_dir.glob(BACKUP_GLOB), key=lambda p: p.stat().st_mtime, reverse=True)
    for old in backups[keep:]:
        old.unlink(missing_ok=True)


def should_backup_before(command: str | None, current_heads: set[str], script_heads: set[str]) -> bool:
    """Decide whether a migration command should back up the database first.

    - Fresh database (no version row): nothing to protect.
    - upgrade: only when there is something to apply.
    - downgrade: always, since it can drop data.
    - anything else (current, history, stamp...): never.
    """
    if not current_heads:
        return False
    if command == "upgrade":
        return current_heads != script_heads
    return command == "downgrade"


@dataclass(frozen=True)
class OrphanGroup:
    table: str
    parent: str
    count: int
    sample_rowids: tuple[int, ...]


def find_orphans(db_path: Path, sample: int = 5) -> list[OrphanGroup]:
    """Rows whose foreign keys point at missing parents, grouped by table and parent.

    `PRAGMA foreign_key_check` works even while foreign key enforcement is off.
    """
    conn = sqlite3.connect(str(db_path))
    try:
        rows = conn.execute("PRAGMA foreign_key_check").fetchall()
    finally:
        conn.close()

    groups: dict[tuple[str, str], list[int]] = {}
    for table, rowid, parent, _fkid in rows:
        groups.setdefault((table, parent), []).append(rowid)
    return [
        OrphanGroup(table, parent, len(ids), tuple(ids[:sample]))
        for (table, parent), ids in sorted(groups.items())
    ]
