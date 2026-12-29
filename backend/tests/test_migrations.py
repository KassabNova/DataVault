"""Migration tests: a fresh database matches the models, and every migration
can be downgraded and re-applied."""
import pytest
from alembic import command
from sqlalchemy import create_engine, inspect, text

from app.database import Base
from app.models import audit, card, catalog, job, sku, customer, game, order, price, sale, scan, setting, tournament, account, event, ops  # noqa: F401
from app.services.search import CREATE_FTS

from tests.conftest import alembic_config


def _tables(db_path) -> set[str]:
    engine = create_engine(f"sqlite:///{db_path}")
    try:
        return set(inspect(engine).get_table_names())
    finally:
        engine.dispose()


def test_fresh_upgrade_creates_every_model_table(tmp_path):
    db_path = tmp_path / "fresh.db"
    command.upgrade(alembic_config(db_path), "head")

    missing = set(Base.metadata.tables) - _tables(db_path)

    assert missing == set()


def test_fresh_upgrade_creates_card_hash(tmp_path):
    db_path = tmp_path / "fresh.db"
    command.upgrade(alembic_config(db_path), "head")

    assert "card_hash" in _tables(db_path)


def test_downgrade_to_base_and_upgrade_again(tmp_path):
    db_path = tmp_path / "roundtrip.db"
    cfg = alembic_config(db_path)

    command.upgrade(cfg, "head")
    command.downgrade(cfg, "base")
    command.upgrade(cfg, "head")

    assert set(Base.metadata.tables) <= _tables(db_path)


def test_downgrade_with_runtime_fts_table_present(tmp_path):
    """The app creates the FTS5 search table at runtime. Downgrading must not
    collide with it (the old downgrade re-created its shadow tables)."""
    db_path = tmp_path / "fts.db"
    cfg = alembic_config(db_path)
    command.upgrade(cfg, "head")
    engine = create_engine(f"sqlite:///{db_path}")
    with engine.begin() as conn:
        conn.execute(text(CREATE_FTS))
    engine.dispose()

    command.downgrade(cfg, "f5a8013e8290")
    command.upgrade(cfg, "head")

    engine = create_engine(f"sqlite:///{db_path}")
    with engine.connect() as conn:
        sql = conn.execute(text("SELECT sql FROM sqlite_master WHERE name = 'card_search'")).scalar_one()
    engine.dispose()
    assert "fts5" in sql.lower()


@pytest.mark.parametrize("table", ["audit_log", "tournament", "card_hash"])
def test_catch_up_migration_keeps_existing_rows(tmp_path, table):
    """On databases that already had the hand-made tables, the catch-up
    migration must not touch them."""
    db_path = tmp_path / "existing.db"
    cfg = alembic_config(db_path)
    command.upgrade(cfg, "c2c3ea2ec7b6")
    engine = create_engine(f"sqlite:///{db_path}")
    with engine.begin() as conn:
        conn.execute(text("CREATE TABLE card_hash (card_id TEXT PRIMARY KEY, phash INTEGER NOT NULL, phash16 BLOB)"))
        conn.execute(text("INSERT INTO card_hash VALUES ('c1', 42, NULL)"))
        conn.execute(text("CREATE TABLE audit_log (id INTEGER PRIMARY KEY, entity_type VARCHAR, entity_id INTEGER, action VARCHAR, changes VARCHAR, user VARCHAR, created_at DATETIME)"))
        conn.execute(text("INSERT INTO audit_log (entity_type, entity_id, action) VALUES ('sale', 1, 'void')"))
        conn.execute(text("CREATE TABLE tournament (id INTEGER PRIMARY KEY, name VARCHAR, game_id VARCHAR, format VARCHAR, status VARCHAR, max_players INTEGER, entry_fee REAL, current_round INTEGER, created_at DATETIME)"))
        conn.execute(text("INSERT INTO tournament (name, game_id) VALUES ('FNM', 'mtg')"))
    engine.dispose()

    command.upgrade(cfg, "3d1e7a9b4c20")  # the catch-up revision; E1 later deletes POC rows on purpose

    engine = create_engine(f"sqlite:///{db_path}")
    with engine.connect() as conn:
        count = conn.execute(text(f"SELECT count(*) FROM {table}")).scalar_one()
    engine.dispose()
    assert count == 1


def test_e4_schema_backfills_riftbound_tcgplayer_id(tmp_path):
    db_path = tmp_path / "e4.db"
    cfg = alembic_config(db_path)
    command.upgrade(cfg, "5b2f0c6e8a11")
    engine = create_engine(f"sqlite:///{db_path}")
    with engine.begin() as conn:
        conn.execute(text("INSERT INTO game (id, name, enabled, created_at) VALUES ('riftbound', 'Riftbound', 1, CURRENT_TIMESTAMP), ('mtg', 'Magic', 1, CURRENT_TIMESTAMP)"))
        conn.execute(text("INSERT INTO card_set (id, game_id, code, name) VALUES ('riftbound:origins', 'riftbound', 'origins', 'Origins')"))
        conn.execute(text(
            "INSERT INTO card (id, game_id, set_id, collector_number, name_en, external_ids, created_at, updated_at) VALUES "
            "('riftbound:origins:001/298', 'riftbound', 'riftbound:origins', '001/298', 'Blazing Scorcher', "
            "'{\"tcg_product_id\": 652771}', CURRENT_TIMESTAMP, CURRENT_TIMESTAMP)"))
    engine.dispose()

    command.upgrade(cfg, "head")

    engine = create_engine(f"sqlite:///{db_path}")
    with engine.connect() as conn:
        assert conn.execute(text("SELECT tcgplayer_id FROM card")).scalar_one() == 652771
        rows = dict(conn.execute(text("SELECT id, catalog_source FROM game")).all())
    engine.dispose()
    assert rows == {"riftbound": "tcgcsv", "mtg": "scryfall"}
