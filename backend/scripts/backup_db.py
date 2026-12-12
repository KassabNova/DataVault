"""Make a consistent copy of the database (safe while the app is running).

    python -m scripts.backup_db [path/to/store.db]

Use this instead of `cp`: with WAL enabled, recent writes may still be in
store.db-wal, which a plain file copy can miss.
"""
import sys
from pathlib import Path

from app.db_tools import backup_database

DEFAULT_DB = Path(__file__).resolve().parent.parent / "data" / "store.db"


def main(argv: list[str]) -> int:
    db_path = Path(argv[1]) if len(argv) > 1 else DEFAULT_DB
    print(backup_database(db_path, label="manual"))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
