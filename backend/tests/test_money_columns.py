"""E0 task 4: last float money columns converted to integers."""
from alembic import command
from sqlalchemy import create_engine, inspect, text

from tests.conftest import alembic_config


def test_migration_converts_values_and_round_trips(tmp_path):
    db = tmp_path / "m.db"
    cfg = alembic_config(db)
    command.upgrade(cfg, "9f6a4c3d2e77")
    eng = create_engine(f"sqlite:///{db}")
    with eng.begin() as c:
        c.execute(text("INSERT INTO game (id, name, enabled, created_at) VALUES ('mtg', 'Magic', 1, CURRENT_TIMESTAMP)"))
        c.execute(text("INSERT INTO pricing_rule (game_id, sell_multiplier, buy_multiplier, priority) VALUES ('mtg', 1.15, 0.555, 1)"))
        c.execute(text("INSERT INTO tournament (name, game_id, entry_fee) VALUES ('FNM', 'mtg', 150.005)"))
    command.upgrade(cfg, "a1c4e7f2b388")  # the money-column revision (E3 later rebuilds tournament)
    with eng.connect() as c:
        assert c.execute(text("SELECT sell_multiplier_bp, buy_multiplier_bp FROM pricing_rule")).one() == (11500, 5550)
        assert c.execute(text("SELECT entry_fee_cents FROM tournament")).scalar() == 15001
    cols = {t: {col["name"]: str(col["type"]) for col in inspect(eng).get_columns(t)} for t in ("tournament", "pricing_rule")}
    assert "entry_fee" not in cols["tournament"] and cols["tournament"]["entry_fee_cents"] == "INTEGER"
    assert "sell_multiplier" not in cols["pricing_rule"]
    eng.dispose()

    command.downgrade(cfg, "9f6a4c3d2e77")
    eng = create_engine(f"sqlite:///{db}")
    with eng.connect() as c:
        assert c.execute(text("SELECT sell_multiplier, buy_multiplier FROM pricing_rule")).one() == (1.15, 0.555)
        assert c.execute(text("SELECT entry_fee FROM tournament")).scalar() == 150.01
    eng.dispose()


def test_no_float_money_columns_left_outside_price_record(tmp_path):
    """price_record is dropped by E4 task 11; nothing else may store money as REAL."""
    db = tmp_path / "f.db"
    command.upgrade(alembic_config(db), "head")
    eng = create_engine(f"sqlite:///{db}")
    insp = inspect(eng)
    floats = [(t, c["name"]) for t in insp.get_table_names() if t != "price_record"
              for c in insp.get_columns(t) if str(c["type"]) in ("FLOAT", "REAL")
              and any(w in c["name"] for w in ("price", "fee", "cost", "total", "amount", "multiplier", "cents"))]
    eng.dispose()
    assert [f for f in floats if f != ("card", "cost")] == []    # card.cost is a game number (mana value, HP), not money


async def test_api_uses_integer_fields(client):
    await client.post("/api/v1/games", json={"id": "mtg", "name": "Magic"})
    r = await client.post("/api/v1/pricing/rules", json={"game_id": "mtg", "sell_multiplier_bp": 12000})
    assert r.status_code == 201 and r.json()["sell_multiplier_bp"] == 12000
    assert (await client.get("/api/v1/pricing/rules")).json()[0]["buy_multiplier_bp"] == 6000
    t = await client.post("/api/v1/tournaments", json={"name": "FNM", "game_id": "mtg", "entry_fee_cents": 15000})
    assert t.status_code == 201 and t.json()["entry_fee_cents"] == 15000


def test_migration_handles_hand_made_tournament_table(tmp_path):
    """The real store DB's tournament table came from raw SQL with DEFAULT "registration"."""
    db = tmp_path / "r.db"
    cfg = alembic_config(db)
    command.upgrade(cfg, "9f6a4c3d2e77")
    eng = create_engine(f"sqlite:///{db}")
    with eng.begin() as c:
        c.execute(text("DROP TABLE tournament"))
        c.execute(text('CREATE TABLE tournament (id INTEGER PRIMARY KEY AUTOINCREMENT, name VARCHAR NOT NULL, '
                       'game_id VARCHAR NOT NULL, format VARCHAR, status VARCHAR DEFAULT "registration", '
                       'max_players INTEGER, entry_fee REAL DEFAULT 0, current_round INTEGER DEFAULT 0, '
                       'created_at DATETIME DEFAULT CURRENT_TIMESTAMP)'))
        c.execute(text("INSERT INTO tournament (name, game_id, entry_fee) VALUES ('x', 'mtg', 99.5)"))
    eng.dispose()
    command.upgrade(cfg, "a1c4e7f2b388")
    eng = create_engine(f"sqlite:///{db}")
    with eng.connect() as c:
        assert c.execute(text("SELECT entry_fee_cents FROM tournament")).scalar() == 9950
    eng.dispose()
