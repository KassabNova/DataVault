"""E1 task 2: SKU tables and the legacy data copy."""
import pytest
from alembic import command
from sqlalchemy import create_engine, text
from sqlalchemy.exc import IntegrityError

from app.pos.legacy_migration import apply_plan, build_plan

from tests.conftest import alembic_config


@pytest.fixture
def engine(tmp_path):
    db = tmp_path / "legacy.db"
    command.upgrade(alembic_config(db), "head")
    eng = create_engine(f"sqlite:///{db}")
    with eng.begin() as c:
        c.execute(text("INSERT INTO game (id, name, enabled, created_at) VALUES ('mtg', 'Magic', 1, CURRENT_TIMESTAMP)"))
        c.execute(text("INSERT INTO card_set (id, game_id, code, name) VALUES ('mtg:blb', 'mtg', 'blb', 'Bloomburrow')"))
        for cid, name in (("mtg:blb:280", "Lumra"), ("mtg:blb:1", "Alpha")):
            c.execute(text("INSERT INTO card (id, game_id, set_id, collector_number, name_en, created_at, updated_at) "
                           "VALUES (:i, 'mtg', 'mtg:blb', :n, :name, CURRENT_TIMESTAMP, CURRENT_TIMESTAMP)"),
                      {"i": cid, "n": cid.split(":")[-1], "name": name})
        inv = "INSERT INTO inventory_item (id, card_id, quantity, condition, language, is_foil, purchase_price, listed_price, available_online, online_quantity, added_at, updated_at) VALUES "
        c.execute(text(inv + "(1, 'mtg:blb:280', 3, 'NM', 'en', 0, NULL, 6.84, 1, 2, CURRENT_TIMESTAMP, CURRENT_TIMESTAMP)"))
        c.execute(text(inv + "(2, 'mtg:blb:280', 3, 'LP', 'en', 0, 2.78, 6.84, 0, 0, CURRENT_TIMESTAMP, CURRENT_TIMESTAMP)"))
        c.execute(text(inv + "(3, 'mtg:blb:1', 1, 'NM', 'en', 1, NULL, NULL, 0, 0, CURRENT_TIMESTAMP, CURRENT_TIMESTAMP)"))
        prod = "INSERT INTO product (id, name, game_id, product_type, sku, barcode, msrp, listed_price, quantity, available_online, online_quantity, created_at) VALUES "
        c.execute(text(prod + "(1, 'Bloomburrow Booster Box', 'mtg', 'box', 'MTG-BLB-BOX', '0195166253121', 2500, 2200, 5, 1, 2, CURRENT_TIMESTAMP)"))
        c.execute(text(prod + "(2, 'Unstocked import', 'mtg', 'accessory', 'tcg-123', NULL, NULL, 99, 0, 0, 0, CURRENT_TIMESTAMP)"))
        c.execute(text("INSERT INTO sale (id, subtotal, discount, tax, total, payment_method, notes, created_at) VALUES (1, 16.0, 1.0, 0, 15.0, 'cash', NULL, '2026-06-20 06:35:37')"))
        c.execute(text("INSERT INTO sale_item (id, sale_id, inventory_item_id, quantity, unit_price, condition) VALUES (1, 1, 1, 2, 8.0, 'NM')"))
        c.execute(text("INSERT INTO sale (id, subtotal, discount, tax, total, payment_method, notes, created_at) VALUES (2, 6.84, 0, 0, 6.84, 'card', '[VOIDED] oops', '2026-07-01 10:00:00')"))
        c.execute(text("INSERT INTO sale_item (id, sale_id, inventory_item_id, quantity, unit_price, condition) VALUES (2, 2, 2, 1, 6.84, 'LP')"))
        c.execute(text("INSERT INTO customer (id, email, hashed_password, name, is_active, created_at) VALUES (1, 'a@b.c', 'x', 'A', 1, CURRENT_TIMESTAMP)"))
        o = 'INSERT INTO "order" (id, customer_id, status, subtotal, total, pickup_date, payment_status, created_at, updated_at) VALUES '
        c.execute(text(o + "(1, 1, 'confirmed', 2200, 2200, '2026-07-01', 'pending', CURRENT_TIMESTAMP, CURRENT_TIMESTAMP)"))
        c.execute(text(o + "(2, 1, 'picked_up', 13.68, 13.68, '2026-07-01', 'paid', CURRENT_TIMESTAMP, CURRENT_TIMESTAMP)"))
        oi = "INSERT INTO order_item (id, order_id, inventory_item_id, product_id, quantity, unit_price, item_name) VALUES "
        c.execute(text(oi + "(1, 1, NULL, 1, 1, 2200, 'Bloomburrow Booster Box')"))
        c.execute(text(oi + "(2, 2, 1, NULL, 2, 6.84, 'Lumra')"))
        c.execute(text("INSERT INTO trade_in (id, total_payout, payment_method, created_at) VALUES (1, 8.34, 'cash', CURRENT_TIMESTAMP)"))
        c.execute(text("INSERT INTO trade_in_item (id, trade_in_id, card_id, quantity, condition, language, is_foil, offered_price) VALUES (1, 1, 'mtg:blb:280', 3, 'LP', 'en', 0, 2.78)"))
    yield eng
    eng.dispose()


def test_seeded_categories(engine):
    with engine.connect() as c:
        cats = dict(c.execute(text("SELECT id, default_tax_category_id FROM sku_category")).all())
        modes = dict(c.execute(text("SELECT id, price_mode FROM tax_category")).all())
    assert cats["single"] == "iva16" and cats["drink"] == "iva16_incl" and len(cats) == 9
    assert modes == {"iva16": "add", "iva16_incl": "included", "tasa0": "add", "exento": "add"}


def test_plan_maps_stock_prices_and_reservations(engine):
    with engine.connect() as c:
        p = build_plan(c)
    assert p.problems == []
    by_ref = {s["legacy_ref"]: s for s in p.skus}
    nm = by_ref["inventory_item:1"]
    assert (nm["shelf_price_cents"], nm["quantity"], nm["reserved_quantity"], nm["finish"]) == (684, 3, 0, "normal")
    assert by_ref["inventory_item:2"]["cost_cents"] == 278
    assert by_ref["inventory_item:3"]["finish"] == "foil" and by_ref["inventory_item:3"]["name"].endswith("· Foil")
    box = by_ref["product:1"]
    assert (box["category_id"], box["shelf_price_cents"], box["quantity"], box["reserved_quantity"], box["cost_cents"]) == (
        "sealed", 220000, 5, 1, None)  # confirmed order reserves 1; MSRP is not a cost
    assert "product:2" not in by_ref  # unstocked, unreferenced import is left behind
    assert {b["barcode"] for b in p.barcodes} == {"0195166253121", "MTG-BLB-BOX"}


def test_plan_sales_orders_and_trade_ins(engine):
    with engine.connect() as c:
        p = build_plan(c)
    assert p.sale_headers[1] == {"number": "2026-000001", "status": "completed", "subtotal_cents": 1600,
                                 "discount_cents": 100, "net_cents": 1500, "tax_cents": 0, "total_cents": 1500,
                                 "legacy": True}
    assert p.sale_headers[2]["status"] == "voided" and p.sale_headers[2]["number"] == "2026-000002"
    line = next(l for l in p.sale_lines if l["sale_id"] == 1)
    assert (line["unit_shelf_cents"], line["ticket_discount_cents"], line["total_cents"], line["tax_rate_bp"]) == (800, 100, 1500, 0)
    assert [x["method"] for x in p.sale_payments] == ["cash", "card"]
    assert sorted(l["unit_price_cents"] * l["quantity"] for l in p.order_lines) == [1368, 220000]
    assert p.trade_in_items[1]["sku_id"] == next(s["id"] for s in p.skus if s["legacy_ref"] == "inventory_item:2")
    assert p.report["sales"]["old_total_cents"] == p.report["sales"]["new_total_cents"] == 2184


def test_apply_writes_rows_once(engine):
    with engine.begin() as c:
        apply_plan(c, build_plan(c))
    with engine.connect() as c:
        assert c.execute(text("SELECT COUNT(*), SUM(quantity) FROM sku")).one() == (4, 12)
        assert c.execute(text("SELECT SUM(delta) FROM stock_movement")).scalar() == 12
        assert c.execute(text("SELECT COUNT(*) FROM sale_line WHERE net_cents + tax_cents != total_cents")).scalar() == 0
    with engine.begin() as c, pytest.raises(RuntimeError, match="runs once"):
        apply_plan(c, build_plan(c))


def test_orphan_inventory_is_reported(engine):
    with engine.begin() as c:
        c.execute(text("INSERT INTO inventory_item (id, card_id, quantity, condition, language, is_foil, available_online, online_quantity, added_at, updated_at) VALUES (9, 'mtg:gone:1', 1, 'NM', 'en', 0, 0, 0, CURRENT_TIMESTAMP, CURRENT_TIMESTAMP)"))
        p = build_plan(c)
    assert any("inventory_item 9" in x for x in p.problems)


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


def test_check_script_on_a_copy(engine, tmp_path):
    from scripts.check_e1_migration import check
    db = tmp_path / "legacy.db"
    out = check(db)
    assert all(out["checks"].values()), out
    with engine.connect() as c:  # original untouched
        assert c.execute(text("SELECT COUNT(*) FROM sku")).scalar() == 0
