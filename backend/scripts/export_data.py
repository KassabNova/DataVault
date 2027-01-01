"""Portable bundle of everything that can't be downloaded again, to move the store to another machine without
starting from scratch. Safe while the app runs (SQLite online backup).

    python -m scripts.export_data                 # → data/exports/tcg-data-<UTC time>.tar
    python -m scripts.export_data --with-images   # also the image originals (E7; can be ~30 GB)

In the bundle: store.db and history.db (checked), the TCGCSV day archive and current files, the daily Scryfall price
files, product and Taller photos, set icons, scanner calibration samples, and MANIFEST.json. Left out on purpose
(rebuilt or re-downloaded): data/backups, scans in progress, the Scryfall bulk file, image variants, old exports.
Restore with `python -m scripts.import_data <bundle>` (docs/DEPLOYMENT.md §10).
"""
from __future__ import annotations

import argparse
import hashlib
import json
import sqlite3
import tarfile
import tempfile
from datetime import datetime, timezone
from pathlib import Path

from app.config import settings

FOLDERS = ["tcgcsv", "scryfall/archive", "product_images", "taller", "set-icons", "recognition/calibration"]
IMAGE_FOLDERS = ["images/originals", "images/manifests"]


def _sha(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def _copy_db(src: Path, dst: Path) -> dict:
    a, b = sqlite3.connect(str(src)), sqlite3.connect(str(dst))
    try:
        a.backup(b)
    finally:
        b.close()
        a.close()
    c = sqlite3.connect(str(dst))
    try:
        check = c.execute("PRAGMA integrity_check").fetchone()[0]
    finally:
        c.close()
    if check != "ok":
        raise SystemExit(f"{src.name}: integrity_check failed: {check}")
    return {"bytes": dst.stat().st_size, "sha256": _sha(dst)}


def export(data_dir: Path, out_dir: Path, with_images: bool = False, images_dir: Path | None = None) -> Path:
    out_dir.mkdir(parents=True, exist_ok=True)
    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    target = out_dir / f"tcg-data-{stamp}.tar"
    manifest: dict = {"created_at": stamp, "with_images": with_images, "databases": {}, "folders": {}}
    with tempfile.TemporaryDirectory(dir=out_dir) as tmp, tarfile.open(str(target) + ".part", "w") as tar:
        for name in ("store.db", "history.db"):
            src = data_dir / name
            if src.exists():
                copy = Path(tmp) / name
                manifest["databases"][name] = _copy_db(src, copy)
                tar.add(copy, arcname=name)
        folders = [(f, data_dir / f) for f in FOLDERS]
        if with_images:
            root = images_dir or data_dir / "images"
            folders += [(f, root / f.split("/", 1)[1]) for f in IMAGE_FOLDERS]
        for arc, path in folders:
            if path.is_dir():
                files = [p for p in path.rglob("*") if p.is_file() and not p.name.endswith((".part", ".tmp"))]
                for p in files:
                    tar.add(p, arcname=f"{arc}/{p.relative_to(path)}")
                manifest["folders"][arc] = {"files": len(files), "bytes": sum(p.stat().st_size for p in files)}
        m = Path(tmp) / "MANIFEST.json"
        m.write_text(json.dumps(manifest, indent=2))
        tar.add(m, arcname="MANIFEST.json")
    Path(str(target) + ".part").replace(target)
    return target


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--with-images", action="store_true", help="include the image originals (E7)")
    ap.add_argument("--out", type=Path, default=None, help="folder for the bundle (default data/exports)")
    a = ap.parse_args()
    data = Path(settings.data_dir)
    images = Path(settings.images_dir) if settings.images_dir else None
    path = export(data, a.out or data / "exports", a.with_images, images)
    print(f"{path}  ({path.stat().st_size / 1e6:.0f} MB)")


if __name__ == "__main__":
    main()
