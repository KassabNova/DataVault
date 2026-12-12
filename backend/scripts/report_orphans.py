"""List rows whose foreign keys point at missing parents.

Run before turning on PRAGMA foreign_keys=ON; enforcement waits until this
report is clean.

    python -m scripts.report_orphans [path/to/store.db]
"""
import sys
from pathlib import Path

from app.db_tools import find_orphans

DEFAULT_DB = Path(__file__).resolve().parent.parent / "data" / "store.db"


def main(argv: list[str]) -> int:
    db_path = Path(argv[1]) if len(argv) > 1 else DEFAULT_DB
    groups = find_orphans(db_path)
    if not groups:
        print(f"No orphan rows in {db_path}")
        return 0
    total = sum(g.count for g in groups)
    print(f"{total} orphan rows in {db_path}\n")
    print(f"{'table':<20} {'missing parent':<16} {'rows':>8}  sample rowids")
    for g in groups:
        print(f"{g.table:<20} {g.parent:<16} {g.count:>8}  {', '.join(map(str, g.sample_rowids))}")
    return 1


if __name__ == "__main__":
    sys.exit(main(sys.argv))
