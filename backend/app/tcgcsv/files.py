"""Local store for TCGCSV files (E4 R3).

    <data_dir>/tcgcsv/current/<game>/Groups.csv
    <data_dir>/tcgcsv/current/<game>/<groupId>.csv
    <data_dir>/tcgcsv/current/<game>/DATA_DATE
    <data_dir>/tcgcsv/archive/<game>/<YYYY-MM-DD>.zip
    <data_dir>/tcgcsv/tmp/

`current/` only ever holds validated files (written to tmp, then renamed). When
a new day's data arrives, the previous day's `current/` files are zipped into
the archive first. The app never reads the archive.
"""
from __future__ import annotations

import os
import zipfile
from pathlib import Path


class FileStore:
    def __init__(self, root: Path):
        self.root = Path(root)
        self.tmp = self.root / "tmp"

    def current_dir(self, game: str) -> Path:
        return self.root / "current" / game

    def archive_dir(self, game: str) -> Path:
        return self.root / "archive" / game

    def data_date(self, game: str) -> str | None:
        f = self.current_dir(game) / "DATA_DATE"
        return f.read_text().strip() if f.exists() else None

    def set_data_date(self, game: str, date: str) -> None:
        self._atomic_write(self.current_dir(game) / "DATA_DATE", date.encode())

    def rotate(self, game: str, new_date: str) -> Path | None:
        """Zip the current files into archive/<old date>.zip when `new_date` is
        newer than the data in current/. Returns the zip path, or None when
        there is nothing to rotate. Safe to call repeatedly."""
        old = self.data_date(game)
        cur = self.current_dir(game)
        if not old or old >= new_date or not cur.exists():
            return None
        files = sorted(p for p in cur.glob("*.csv"))
        if not files:
            return None
        self.archive_dir(game).mkdir(parents=True, exist_ok=True)
        target = self.archive_dir(game) / f"{old}.zip"
        if not target.exists():
            self.tmp.mkdir(parents=True, exist_ok=True)
            partial = self.tmp / f"{game}-{old}.zip.part"
            with zipfile.ZipFile(partial, "w", compression=zipfile.ZIP_DEFLATED) as z:
                for f in files:
                    z.write(f, arcname=f.name)
            os.replace(partial, target)
        return target

    def write_current(self, game: str, name: str, data: bytes) -> Path:
        return self._atomic_write(self.current_dir(game) / name, data)

    def read_current(self, game: str, name: str) -> bytes | None:
        f = self.current_dir(game) / name
        return f.read_bytes() if f.exists() else None

    def archive_bytes(self, game: str) -> int:
        d = self.archive_dir(game)
        return sum(f.stat().st_size for f in d.glob("*.zip")) if d.exists() else 0

    def _atomic_write(self, target: Path, data: bytes) -> Path:
        target.parent.mkdir(parents=True, exist_ok=True)
        self.tmp.mkdir(parents=True, exist_ok=True)
        partial = self.tmp / f"{target.parent.name}-{target.name}.part"
        partial.write_bytes(data)
        os.replace(partial, target)
        return target
