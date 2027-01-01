"""Put a bundle from `scripts.export_data` into a data folder (new machine, before the first start).

    python -m scripts.import_data data/exports/tcg-data-<time>.tar          # refuses if store.db exists
    python -m scripts.import_data <bundle> --force                          # replaces it (old one kept as .before-import)

Checks the databases against MANIFEST.json. Migrations run on the next start, as usual.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import tarfile
from pathlib import Path

from app.config import settings


def _sha(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def import_bundle(bundle: Path, data_dir: Path, force: bool = False, images_dir: Path | None = None) -> dict:
    data_dir.mkdir(parents=True, exist_ok=True)
    if (data_dir / "store.db").exists() and not force:
        raise SystemExit(f"{data_dir / 'store.db'} already exists; use --force to replace it")
    with tarfile.open(bundle) as tar:
        manifest = json.load(tar.extractfile("MANIFEST.json"))
        members = tar.getmembers()
        for m in members:
            if m.name.startswith("/") or ".." in Path(m.name).parts or not (m.isfile() or m.isdir()):
                raise SystemExit(f"unsafe entry in bundle: {m.name}")
        for name in manifest["databases"]:
            old = data_dir / name
            if old.exists():
                old.replace(data_dir / f"{name}.before-import")
            for suffix in ("-wal", "-shm"):
                (data_dir / f"{name}{suffix}").unlink(missing_ok=True)
        for m in members:
            if m.name == "MANIFEST.json":
                continue
            root = data_dir
            name = m.name
            if images_dir and name.startswith("images/"):
                root, name = images_dir, name.split("/", 1)[1]
            dest = root / name
            dest.parent.mkdir(parents=True, exist_ok=True)
            with tar.extractfile(m) as src, open(dest, "wb") as out:
                out.write(src.read())
    for name, info in manifest["databases"].items():
        if _sha(data_dir / name) != info["sha256"]:
            raise SystemExit(f"{name}: checksum does not match the bundle")
    return manifest


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("bundle", type=Path)
    ap.add_argument("--force", action="store_true")
    a = ap.parse_args()
    images = Path(settings.images_dir) if settings.images_dir else None
    m = import_bundle(a.bundle, Path(settings.data_dir), a.force, images)
    print(f"imported bundle from {m['created_at']}: {', '.join(m['databases'])}; "
          + ", ".join(f"{k} {v['files']} files" for k, v in m["folders"].items()))


if __name__ == "__main__":
    main()
