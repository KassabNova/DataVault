"""Portable data bundle: export while running, import on a fresh folder, checksums, refuses to overwrite."""
import sqlite3

import pytest

from scripts.export_data import export
from scripts.import_data import import_bundle


def _db(path, value):
    c = sqlite3.connect(str(path))
    c.execute("CREATE TABLE t (v TEXT)")
    c.execute("INSERT INTO t VALUES (?)", (value,))
    c.commit()
    c.close()


def test_roundtrip(tmp_path):
    src = tmp_path / "old"
    (src / "tcgcsv" / "archive" / "mtg").mkdir(parents=True)
    (src / "tcgcsv" / "archive" / "mtg" / "2026-12-30.zip").write_bytes(b"zip")
    (src / "scryfall" / "archive").mkdir(parents=True)
    (src / "scryfall" / "archive" / "2027-01-01.csv.gz").write_bytes(b"gz")
    (src / "backups").mkdir()
    (src / "backups" / "big.db").write_bytes(b"x" * 100)                 # left out
    (src / "images" / "originals" / "scryfall").mkdir(parents=True)
    (src / "images" / "originals" / "scryfall" / "a.webp").write_bytes(b"img")
    _db(src / "store.db", "tienda")
    _db(src / "history.db", "precios")
    bundle = export(src, tmp_path / "out")
    names = __import__("tarfile").open(bundle).getnames()
    assert "store.db" in names and "history.db" in names and "tcgcsv/archive/mtg/2026-12-30.zip" in names
    assert not any(n.startswith(("backups", "images")) for n in names)
    with_img = export(src, tmp_path / "out2", with_images=True)
    assert "images/originals/scryfall/a.webp" in __import__("tarfile").open(with_img).getnames()

    new = tmp_path / "new"
    m = import_bundle(bundle, new)
    assert set(m["databases"]) == {"store.db", "history.db"}
    assert sqlite3.connect(str(new / "store.db")).execute("SELECT v FROM t").fetchone() == ("tienda",)
    assert (new / "scryfall" / "archive" / "2027-01-01.csv.gz").read_bytes() == b"gz"
    with pytest.raises(SystemExit):
        import_bundle(bundle, new)                                       # store.db exists
    import_bundle(bundle, new, force=True)
    assert (new / "store.db.before-import").exists()
    imgs = tmp_path / "imgs"
    import_bundle(with_img, tmp_path / "new2", images_dir=imgs)
    assert (imgs / "originals" / "scryfall" / "a.webp").read_bytes() == b"img"
