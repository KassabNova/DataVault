"""E0 task 2: SQLite pragmas, backup before migrations, orphan report (R11)."""
from alembic import command
from sqlalchemy import create_engine, text

from app.database import engine
from app.db_tools import backup_database, find_orphans, should_backup_before

from tests.conftest import alembic_config


# --- pragmas -----------------------------------------------------------------

async def test_app_connections_use_wal_and_busy_timeout():
    async with engine.connect() as conn:
        journal = (await conn.execute(text("PRAGMA journal_mode"))).scalar_one()
        timeout = (await conn.execute(text("PRAGMA busy_timeout"))).scalar_one()
    assert journal.lower() == "wal"
    assert timeout == 5000


async def test_foreign_keys_not_enforced_yet():
    async with engine.connect() as conn:
        assert (await conn.execute(text("PRAGMA foreign_keys"))).scalar_one() == 0


# --- backup decision ---------------------------------------------------------

def test_should_backup_rules():
    head = {"b"}
    assert should_backup_before("upgrade", {"a"}, head) is True
    assert should_backup_before("upgrade", {"b"}, head) is False      # nothing to apply
    assert should_backup_before("upgrade", set(), head) is False      # fresh database
    assert should_backup_before("downgrade", {"b"}, head) is True
    assert should_backup_before("current", {"a"}, head) is False
    assert should_backup_before(None, {"a"}, head) is False


# --- backup before migrations ------------------------------------------------

def _cfg(db_path, cmd):
    cfg = alembic_config(db_path)
    cfg.attributes["command"] = cmd
    return cfg


def _backups(db_path):
    return sorted((db_path.parent / "backups").glob("store-*.db"))


def test_upgrade_of_existing_db_backs_up_first(tmp_path):
    db_path = tmp_path / "store.db"
    command.upgrade(_cfg(db_path, "upgrade"), "c2c3ea2ec7b6")
    eng = create_engine(f"sqlite:///{db_path}")
    with eng.begin() as conn:
        conn.execute(text("INSERT INTO game (id, name, enabled) VALUES ('mtg', 'Magic', 1)"))
    eng.dispose()
    assert _backups(db_path) == []  # fresh DB was not backed up

    command.upgrade(_cfg(db_path, "upgrade"), "head")

    backups = _backups(db_path)
    assert len(backups) == 1
    assert "c2c3ea2ec7b6" in backups[0].name
    eng = create_engine(f"sqlite:///{backups[0]}")
    with eng.connect() as conn:
        assert conn.execute(text("SELECT version_num FROM alembic_version")).scalar_one() == "c2c3ea2ec7b6"
        assert conn.execute(text("SELECT name FROM game")).scalar_one() == "Magic"
    eng.dispose()


def test_upgrade_with_nothing_pending_makes_no_backup(tmp_path):
    db_path = tmp_path / "store.db"
    command.upgrade(_cfg(db_path, "upgrade"), "head")
    command.upgrade(_cfg(db_path, "upgrade"), "head")
    assert _backups(db_path) == []


def test_downgrade_backs_up_first(tmp_path):
    db_path = tmp_path / "store.db"
    command.upgrade(_cfg(db_path, "upgrade"), "head")
    command.downgrade(_cfg(db_path, "downgrade"), "-1")
    assert len(_backups(db_path)) == 1


def test_backup_includes_uncheckpointed_wal_data(tmp_path):
    db_path = tmp_path / "store.db"
    command.upgrade(alembic_config(db_path), "head")
    writer = __import__("pysqlite3").connect(str(db_path))
    writer.execute("PRAGMA journal_mode=WAL")
    writer.execute("PRAGMA wal_autocheckpoint=0")
    writer.execute("INSERT INTO game (id, name, enabled) VALUES ('pokemon', 'Pokemon', 1)")
    writer.commit()  # row lives only in store.db-wal; writer still open

    backup = backup_database(db_path, label="test")
    writer.close()

    eng = create_engine(f"sqlite:///{backup}")
    with eng.connect() as conn:
        assert conn.execute(text("SELECT count(*) FROM game WHERE id='pokemon'")).scalar_one() == 1
    eng.dispose()


def test_backup_keeps_only_newest(tmp_path):
    db_path = tmp_path / "store.db"
    command.upgrade(alembic_config(db_path), "head")
    for _ in range(4):
        backup_database(db_path, label="x", keep=2)
    assert len(_backups(db_path)) == 2


# --- orphan report -----------------------------------------------------------

def test_find_orphans_groups_by_table_and_parent(tmp_path):
    db_path = tmp_path / "store.db"
    command.upgrade(alembic_config(db_path), "head")
    eng = create_engine(f"sqlite:///{db_path}")
    with eng.begin() as conn:
        for card_id in ("missing-1", "missing-2"):
            conn.execute(
                text("INSERT INTO inventory_item (card_id, quantity, condition, language, is_foil) "
                     "VALUES (:c, 1, 'NM', 'en', 0)"),
                {"c": card_id},
            )
    eng.dispose()

    groups = find_orphans(db_path)

    assert [(g.table, g.parent, g.count) for g in groups] == [("inventory_item", "card", 2)]


def test_find_orphans_empty_on_clean_db(tmp_path):
    db_path = tmp_path / "store.db"
    command.upgrade(alembic_config(db_path), "head")
    assert find_orphans(db_path) == []
