"""Restore the database from a nightly backup (E6 R5.5).

    python -m scripts.restore_db --list                 # backups in TCG_BACKUP_DIR
    python -m scripts.restore_db <store-YYYYMMDD.db.gz> --yes

Stop the app first (docker compose stop backend). The script checks the
backup's integrity, copies the current database to data/backups/ as
store-pre-restore-*.db, replaces it, and runs the migrations. See the README.
"""
import argparse
import sys
from pathlib import Path

from alembic import command
from alembic.config import Config

from app import backup
from app.config import settings

BACKEND = Path(__file__).resolve().parent.parent


def migrate(db_path: Path) -> None:
    cfg = Config(str(BACKEND / "alembic.ini"))
    cfg.set_main_option("script_location", str(BACKEND / "alembic"))
    cfg.set_main_option("sqlalchemy.url", f"sqlite:///{db_path}")
    command.upgrade(cfg, "head")


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("backup", nargs="?", help="backup file (.db.gz or .db); a bare name is looked up in TCG_BACKUP_DIR/db")
    ap.add_argument("--db", type=Path, default=None, help="database to replace (default: TCG_DATABASE_URL)")
    ap.add_argument("--list", action="store_true", help="list the available backups")
    ap.add_argument("--yes", action="store_true", help="confirm that the app is stopped")
    args = ap.parse_args(argv)
    folder = Path(settings.backup_dir) / "db" if settings.backup_dir else None

    if args.list or not args.backup:
        if folder is None or not folder.is_dir():
            print("TCG_BACKUP_DIR no está configurado o no está montado.")
            return 1
        for p in sorted(folder.glob("store-*.db.gz"), reverse=True):
            print(f"{p.name}\t{p.stat().st_size / 1e6:.1f} MB")
        return 0
    src = Path(args.backup)
    if not src.exists() and folder is not None:
        src = folder / args.backup
    db_path = args.db or backup.db_file()
    if not args.yes:
        print(f"Esto reemplaza {db_path} con {src}.\nDetén la app primero y vuelve a correr con --yes.")
        return 2
    try:
        done = backup.restore(src, db_path)
    except backup.BackupError as exc:
        print(f"No se restauró: {exc}")
        return 1
    print(f"Restaurado {src.name} en {db_path}.")
    if done.safety_copy:
        print(f"La base anterior quedó en {done.safety_copy}.")
    migrate(db_path)
    print("Migraciones al día. Ya puedes iniciar la app.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
