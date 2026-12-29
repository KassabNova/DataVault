"""E1 task 2: SKU tables (schema). Legacy POC data is dropped at switch-over, not copied."""
import pytest
from alembic import command
from sqlalchemy import create_engine, text
from sqlalchemy.exc import IntegrityError

from tests.conftest import alembic_config


@pytest.fixture
def engine(tmp_path):
    db = tmp_path / "e1.db"
    command.upgrade(alembic_config(db), "head")
    eng = create_engine(f"sqlite:///{db}")
    with eng.begin() as c:
        c.execute(text("INSERT INTO game (id, name, enabled, created_at) VALUES ('mtg', 'Magic', 1, CURRENT_TIMESTAMP)"))
        c.execute(text("INSERT INTO card_set (id, game_id, code, name) VALUES ('mtg:blb', 'mtg', 'blb', 'Bloomburrow')"))
        for cid in ("mtg:blb:280", "mtg:blb:1"):
            c.execute(text("INSERT INTO card (id, game_id, set_id, collector_number, name_en, created_at, updated_at) "
                           "VALUES (:i, 'mtg', 'mtg:blb', :n, 'X', CURRENT_TIMESTAMP, CURRENT_TIMESTAMP)"),
                      {"i": cid, "n": cid.split(":")[-1]})
    yield eng
    eng.dispose()


def test_seeded_categories(engine):
    with engine.connect() as c:
        cats = dict(c.execute(text("SELECT id, default_tax_category_id FROM sku_category")).all())
        modes = dict(c.execute(text("SELECT id, price_mode FROM tax_category")).all())
    assert cats["single"] == "iva16" and cats["drink"] == "iva16_incl" and len(cats) == 11 and cats["hobby"] == "iva16" and cats["printed_3d"] == "iva16"
    assert modes == {"iva16": "add", "iva16_incl": "included", "tasa0": "add", "exento": "add"}


def test_sku_constraints(engine):
    base = "INSERT INTO sku (code, category_id, name, quantity, reserved_quantity, card_id, condition, language, finish) VALUES "
    with engine.begin() as c:
        c.execute(text(base + "('A', 'single', 'x', 1, 0, 'mtg:blb:1', 'NM', 'en', 'normal')"))
    for bad in ("('B', 'single', 'dup', 1, 0, 'mtg:blb:1', 'NM', 'en', 'normal')",   # duplicate single
                "('C', 'sealed', 'over', 1, 2, NULL, NULL, NULL, NULL)",             # reserved > quantity
                "('D', 'single', 'nofields', 1, 0, 'mtg:blb:280', NULL, NULL, NULL)"):  # single without condition
        with engine.begin() as c, pytest.raises(IntegrityError):
            c.execute(text(base + bad))


def test_one_open_shift(engine):
    with engine.begin() as c:
        c.execute(text("INSERT INTO shift (status, opening_cash_cents) VALUES ('open', 100000)"))
    with engine.begin() as c, pytest.raises(IntegrityError):
        c.execute(text("INSERT INTO shift (status, opening_cash_cents) VALUES ('open', 0)"))
