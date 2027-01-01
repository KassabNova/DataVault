"""Nightly backups to a second disk (E6 R5). File work only; the job in
app.jobs.handlers.nightly_backup calls these from a worker thread.

    $TCG_BACKUP_DIR/
      .tcg-backup-disk           marker written once when the disk is set up
      db/store-YYYYMMDD.db.gz    one per store day, kept by retention()
      tcgcsv/archive/...         append-only copy of $TCG_DATA_DIR/tcgcsv/archive
      images/originals/...       append-only copy of the image mirror (E7)
      manifest-YYYYMMDD.tsv      files copied that night
      LAST_BACKUP.json           result of the last run

Nothing is ever deleted from the backup except database copies that fall out
of retention.
"""
from __future__ import annotations

import gzip
import json
import os
import shutil
import subprocess
from dataclasses import dataclass
from datetime import date, datetime
from pathlib import Path

try:
    import pysqlite3 as sqlite3
except ImportError:  # pragma: no cover
    import sqlite3  # type: ignore[no-redef]

from app.config import settings

MARKER = ".tcg-backup-disk"
DB_PREFIX = "store-"
DB_SUFFIX = ".db.gz"


class BackupError(RuntimeError):
    pass


def db_file() -> Path:
    """The SQLite file behind TCG_DATABASE_URL."""
    url = settings.database_url
    path = url.split(":///", 1)[1] if ":///" in url else url
    return Path(path).resolve()


def _mount_point(path: Path) -> Path:
    path = path.resolve()
    while not os.path.ismount(path):
        path = path.parent
    return path


def check_target(backup_dir: Path | None, data_dir: Path, allow_same_device: bool = False) -> Path:
    """Refuse to back up onto the main disk. The marker file is only on the
    backup disk, so a folder left behind when the disk isn't mounted fails."""
    if not backup_dir:
        raise BackupError("TCG_BACKUP_DIR no está configurado: no hay dónde guardar el respaldo")
    backup_dir = Path(backup_dir)
    if not backup_dir.is_dir():
        raise BackupError(f"{backup_dir} no existe; ¿está conectado el disco de respaldo?")
    if not (backup_dir / MARKER).exists():
        raise BackupError(f"falta {MARKER} en {backup_dir}: el disco de respaldo no está montado o no se preparó")
    if not allow_same_device:
        if backup_dir.stat().st_dev == Path(data_dir).resolve().stat().st_dev:
            raise BackupError(f"{backup_dir} está en el mismo disco que los datos; un respaldo ahí no protege de una falla del disco")
        if _mount_point(backup_dir) == Path("/"):
            raise BackupError(f"{backup_dir} no es un disco montado")
    return backup_dir


def integrity_ok(path: Path) -> str:
    conn = sqlite3.connect(f"file:{path}?mode=ro", uri=True)
    try:
        return conn.execute("PRAGMA integrity_check").fetchone()[0]
    finally:
        conn.close()


def backup_database(db_path: Path, backup_dir: Path, day: date) -> dict:
    """Online-backup copy → integrity check → gzip → atomic rename."""
    out_dir = backup_dir / "db"
    out_dir.mkdir(parents=True, exist_ok=True)
    raw = out_dir / f".tmp-{day:%Y%m%d}.db"
    final = out_dir / f"{DB_PREFIX}{day:%Y%m%d}{DB_SUFFIX}"
    tmp_gz = final.with_name(final.name + ".tmp")
    started = datetime.utcnow()
    try:
        src, dst = sqlite3.connect(str(db_path)), sqlite3.connect(str(raw))
        try:
            src.backup(dst)
        finally:
            dst.close()
            src.close()
        check = integrity_ok(raw)
        if check != "ok":
            raise BackupError(f"la copia no pasó integrity_check: {check}")
        with open(raw, "rb") as f_in, gzip.open(tmp_gz, "wb", compresslevel=6) as f_out:
            shutil.copyfileobj(f_in, f_out, 1024 * 1024)
        os.replace(tmp_gz, final)
        return {"file": final.name, "db_bytes": raw.stat().st_size, "gz_bytes": final.stat().st_size,
                "integrity": check, "seconds": round((datetime.utcnow() - started).total_seconds(), 1)}
    finally:
        raw.unlink(missing_ok=True)
        tmp_gz.unlink(missing_ok=True)


HISTORY_KEEP = 8


def backup_history(history_path: Path, backup_dir: Path, day: date, keep: int = HISTORY_KEEP) -> dict:
    """E17 / D16: weekly copy of the price history file (history/history-YYYYMMDD.db.gz), newest `keep` kept."""
    if not history_path.exists():
        return {"skipped": "sin historial"}
    out_dir = backup_dir / "history"
    out_dir.mkdir(parents=True, exist_ok=True)
    raw, final = out_dir / f".tmp-{day:%Y%m%d}.db", out_dir / f"history-{day:%Y%m%d}.db.gz"
    tmp_gz = final.with_name(final.name + ".tmp")
    try:
        src, dst = sqlite3.connect(str(history_path)), sqlite3.connect(str(raw))
        try:
            src.backup(dst)
        finally:
            dst.close()
            src.close()
        check = integrity_ok(raw)
        if check != "ok":
            raise BackupError(f"la copia del historial no pasó integrity_check: {check}")
        with open(raw, "rb") as f_in, gzip.open(tmp_gz, "wb", compresslevel=6) as f_out:
            shutil.copyfileobj(f_in, f_out, 1024 * 1024)
        os.replace(tmp_gz, final)
    finally:
        raw.unlink(missing_ok=True)
        tmp_gz.unlink(missing_ok=True)
    old = sorted(out_dir.glob("history-*.db.gz"))[:-keep]
    for f in old:
        f.unlink()
    return {"file": final.name, "gz_bytes": final.stat().st_size, "pruned": [f.name for f in old]}


def retention(days: list[date], daily: int, weekly: int, monthly: int) -> set[date]:
    """Which database copies to keep: the newest `daily`, plus the newest copy
    of each of the last `weekly` ISO weeks and `monthly` months."""
    ordered = sorted(set(days), reverse=True)
    keep = set(ordered[:daily])
    for key, n in ((lambda d: d.isocalendar()[:2], weekly), (lambda d: (d.year, d.month), monthly)):
        seen: list = []
        for d in ordered:
            k = key(d)
            if k not in seen:
                if len(seen) == n:
                    break
                seen.append(k)
                keep.add(d)
    return keep


def prune_databases(backup_dir: Path, daily: int, weekly: int, monthly: int) -> list[str]:
    files = {}
    for p in (backup_dir / "db").glob(f"{DB_PREFIX}*{DB_SUFFIX}"):
        try:
            files[datetime.strptime(p.name[len(DB_PREFIX):-len(DB_SUFFIX)], "%Y%m%d").date()] = p
        except ValueError:
            continue
    keep = retention(list(files), daily, weekly, monthly)
    removed = []
    for d, p in files.items():
        if d not in keep:
            p.unlink()
            removed.append(p.name)
    return sorted(removed)


def mirror_append_only(src: Path, dst: Path, manifest: Path | None = None) -> dict:
    """Copy files missing (or with a different size) in `dst`. Never deletes."""
    if not src.is_dir():
        return {"copied": 0, "bytes": 0, "skipped": f"{src} no existe"}
    copied = size = 0
    lines = []
    for path in sorted(src.rglob("*")):
        if not path.is_file() or any(part.startswith((".", "tmp")) for part in path.relative_to(src).parts):
            continue
        rel = path.relative_to(src)
        target = dst / rel
        st = path.stat()
        if target.exists() and target.stat().st_size == st.st_size:
            continue
        target.parent.mkdir(parents=True, exist_ok=True)
        part = target.with_name(target.name + ".part")
        shutil.copy2(path, part)
        os.replace(part, target)
        copied += 1
        size += st.st_size
        lines.append(f"{dst.name}/{rel}\t{st.st_size}\n")
    if manifest is not None and lines:
        with open(manifest, "a") as f:
            f.writelines(lines)
    return {"copied": copied, "bytes": size}


def rclone_copy(backup_dir: Path, remote: str, timeout: int = 6 * 3600) -> dict:
    if shutil.which("rclone") is None:
        raise BackupError("rclone no está instalado")
    proc = subprocess.run(["rclone", "copy", str(backup_dir), remote, "--exclude", MARKER],
                          capture_output=True, text=True, timeout=timeout)
    if proc.returncode != 0:
        raise BackupError(f"rclone terminó con {proc.returncode}: {proc.stderr.strip()[-500:]}")
    return {"remote": remote}


def write_last(backup_dir: Path, record: dict) -> None:
    tmp = backup_dir / "LAST_BACKUP.json.tmp"
    tmp.write_text(json.dumps(record, indent=2, default=str))
    os.replace(tmp, backup_dir / "LAST_BACKUP.json")


def read_last(backup_dir: Path | None) -> dict | None:
    try:
        return json.loads((Path(backup_dir) / "LAST_BACKUP.json").read_text()) if backup_dir else None
    except (OSError, ValueError):
        return None


@dataclass
class Restored:
    db_path: Path
    safety_copy: Path | None


def restore(backup: Path, db_path: Path) -> Restored:
    """Replace `db_path` with a backup. The app must be stopped. The current
    database is copied aside first; the caller runs migrations afterwards."""
    from app.db_tools import backup_database as safety_backup
    backup, db_path = Path(backup), Path(db_path)
    if not backup.is_file():
        raise BackupError(f"{backup} no existe")
    tmp = db_path.with_name(db_path.name + ".restore-tmp")
    try:
        opener = gzip.open if backup.name.endswith(".gz") else open
        with opener(backup, "rb") as f_in, open(tmp, "wb") as f_out:
            shutil.copyfileobj(f_in, f_out, 1024 * 1024)
        check = integrity_ok(tmp)
        if check != "ok":
            raise BackupError(f"el respaldo no pasó integrity_check: {check}")
        safety = safety_backup(db_path, label="pre-restore") if db_path.exists() else None
        for side in ("-wal", "-shm"):
            Path(f"{db_path}{side}").unlink(missing_ok=True)
        os.replace(tmp, db_path)
        return Restored(db_path, safety)
    finally:
        tmp.unlink(missing_ok=True)
