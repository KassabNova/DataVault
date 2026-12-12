"""Copy legacy stock and sales into the E1 tables (E1 R2).

`build_plan(conn)` reads inventory_item, product, sale, sale_item, order,
order_item and trade_in_item and computes the rows for sku, sku_barcode,
stock_movement, sale_line, sale_payment and order_line, plus the values the
switch-over migration will set on the sale/order/trade_in headers. It writes
nothing. `apply_plan(conn, plan)` inserts the new rows (the new tables must be
empty). Both take a synchronous SQLAlchemy connection, so they run inside an
Alembic migration or from scripts/check_e1_migration.py.

Rules (E1 design, "Migration"; resolved 2026-12-12):
- Listed prices are tax-included shelf prices, converted to cents.
- Purchase price → cost. Product MSRP is not a cost and is ignored.
- Products are migrated only when they have stock or are referenced by an
  order line or sale; the rest (TCGTracking imports) are left for E4's
  catalog_product.
- Open online orders (pending/confirmed/ready) reserve their units.
- Old sales charged no tax: lines are recorded at 0 % with the old ticket
  discount spread over them.
"""
from __future__ import annotations

import json
from dataclasses import dataclass, field

from sqlalchemy import text
from sqlalchemy.engine import Connection

from app.money import to_cents
from app.pos.tax import LineInput, compute_ticket

OPEN_ORDER_STATUSES = ("pending", "confirmed", "ready")
SEALED_TYPES = {"box": "sealed", "pack": "sealed", "bundle": "sealed", "deck": "sealed", "case": "sealed",
                "accessory": "accessory"}
LANG = {"en": "EN", "es": "ES", "ja": "JP", "jp": "JP"}


@dataclass
class Plan:
    skus: list[dict] = field(default_factory=list)
    barcodes: list[dict] = field(default_factory=list)
    movements: list[dict] = field(default_factory=list)
    sale_lines: list[dict] = field(default_factory=list)
    sale_payments: list[dict] = field(default_factory=list)
    order_lines: list[dict] = field(default_factory=list)
    sale_headers: dict[int, dict] = field(default_factory=dict)
    order_headers: dict[int, dict] = field(default_factory=dict)
    trade_in_items: dict[int, dict] = field(default_factory=dict)
    inventory_map: dict[int, int] = field(default_factory=dict)  # inventory_item.id → sku.id
    product_map: dict[int, int] = field(default_factory=dict)    # product.id → sku.id
    problems: list[str] = field(default_factory=list)
    report: dict = field(default_factory=dict)


def _rows(conn: Connection, sql: str, **params) -> list[dict]:
    return [dict(r._mapping) for r in conn.execute(text(sql), params)]


def _table_exists(conn: Connection, name: str) -> bool:
    return conn.execute(text("SELECT 1 FROM sqlite_master WHERE type='table' AND name=:n"), {"n": name}).first() is not None


def build_plan(conn: Connection) -> Plan:
    p = Plan()
    next_id = 1

    def new_sku(**fields) -> int:
        nonlocal next_id
        sku_id = next_id
        next_id += 1
        p.skus.append({"id": sku_id, "code": f"S{sku_id:06d}", **fields})
        return sku_id

    cards = {r["id"]: r for r in _rows(conn, "SELECT id, game_id, name_en FROM card WHERE id IN "
                                             "(SELECT card_id FROM inventory_item UNION SELECT card_id FROM trade_in_item)")}

    # Reservations from open online orders.
    reserved_inv: dict[int, int] = {}
    reserved_prod: dict[int, int] = {}
    open_orders = {r["id"] for r in _rows(conn, 'SELECT id FROM "order" WHERE status IN (:a, :b, :c)',
                                          a=OPEN_ORDER_STATUSES[0], b=OPEN_ORDER_STATUSES[1], c=OPEN_ORDER_STATUSES[2])}
    order_items = _rows(conn, "SELECT * FROM order_item ORDER BY id")
    for oi in order_items:
        if oi["order_id"] in open_orders:
            if oi["inventory_item_id"]:
                reserved_inv[oi["inventory_item_id"]] = reserved_inv.get(oi["inventory_item_id"], 0) + oi["quantity"]
            elif oi["product_id"]:
                reserved_prod[oi["product_id"]] = reserved_prod.get(oi["product_id"], 0) + oi["quantity"]

    # Singles.
    for inv in _rows(conn, "SELECT * FROM inventory_item ORDER BY id"):
        card = cards.get(inv["card_id"])
        if card is None:
            p.problems.append(f"inventory_item {inv['id']}: card {inv['card_id']} not found, skipped")
            continue
        finish = "foil" if inv["is_foil"] else "normal"
        name = f"{card['name_en']} · {inv['condition']} · {LANG.get(inv['language'], inv['language'].upper())}"
        if finish == "foil":
            name += " · Foil"
        reserved = reserved_inv.get(inv["id"], 0)
        if reserved > inv["quantity"]:
            p.problems.append(f"inventory_item {inv['id']}: {reserved} reserved but {inv['quantity']} in stock; reserving {inv['quantity']}")
            reserved = inv["quantity"]
        sku_id = new_sku(
            category_id="single", name=name, game_id=card["game_id"], card_id=inv["card_id"],
            condition=inv["condition"], language=inv["language"], finish=finish,
            shelf_price_cents=to_cents(inv["listed_price"]), cost_cents=to_cents(inv["purchase_price"]),
            quantity=inv["quantity"], reserved_quantity=reserved, tracked=True,
            available_online=bool(inv["available_online"]), online_quantity=inv["online_quantity"] or 0,
            legacy_ref=f"inventory_item:{inv['id']}")
        p.inventory_map[inv["id"]] = sku_id
        p.movements.append({"sku_id": sku_id, "delta": inv["quantity"], "reserved_delta": reserved,
                            "quantity_after": inv["quantity"], "reason": "migration",
                            "ref_type": "inventory_item", "ref_id": str(inv["id"]),
                            "unit_cost_cents": to_cents(inv["purchase_price"])})

    # Sealed and other products that matter.
    referenced = {oi["product_id"] for oi in order_items if oi["product_id"]}
    catalog_ids = set()
    if _table_exists(conn, "catalog_product"):
        catalog_ids = {r["id"] for r in _rows(conn, "SELECT id FROM catalog_product")}
    for prod in _rows(conn, "SELECT * FROM product WHERE quantity > 0 OR id IN (SELECT product_id FROM order_item WHERE product_id IS NOT NULL) ORDER BY id"):
        code = prod["sku"] or ""
        catalog_id = f"tcg:{code[4:]}" if code.startswith("tcg-") and f"tcg:{code[4:]}" in catalog_ids else None
        reserved = min(reserved_prod.get(prod["id"], 0), prod["quantity"])
        sku_id = new_sku(
            category_id=SEALED_TYPES.get(prod["product_type"], "sealed"), name=prod["name"], game_id=prod["game_id"],
            catalog_product_id=catalog_id, shelf_price_cents=to_cents(prod["listed_price"]), cost_cents=None,
            quantity=prod["quantity"], reserved_quantity=reserved, tracked=True,
            available_online=bool(prod["available_online"]), online_quantity=prod["online_quantity"] or 0,
            image_url=prod["image_url"], notes=prod["description"], legacy_ref=f"product:{prod['id']}")
        p.product_map[prod["id"]] = sku_id
        for barcode in {b for b in (prod["barcode"], code if code and not code.startswith("tcg-") else None) if b}:
            p.barcodes.append({"barcode": barcode, "sku_id": sku_id})
        p.movements.append({"sku_id": sku_id, "delta": prod["quantity"], "reserved_delta": reserved,
                            "quantity_after": prod["quantity"], "reason": "migration",
                            "ref_type": "product", "ref_id": str(prod["id"]), "unit_cost_cents": None})
        if prod["id"] not in referenced and prod["quantity"] <= 0:
            p.problems.append(f"product {prod['id']} migrated with no stock")

    sku_by_id = {s["id"]: s for s in p.skus}

    # Sales.
    year_seq: dict[str, int] = {}
    old_sales_total = 0
    for sale in _rows(conn, "SELECT * FROM sale ORDER BY created_at, id"):
        items = _rows(conn, "SELECT * FROM sale_item WHERE sale_id = :s ORDER BY id", s=sale["id"])
        lines = []
        for it in items:
            sku_id = p.inventory_map.get(it["inventory_item_id"])
            if sku_id is None:
                p.problems.append(f"sale {sale['id']}: inventory_item {it['inventory_item_id']} not migrated")
            lines.append((it, sku_id))
        total_cents = to_cents(sale["total"])
        old_sales_total += total_cents
        discount = to_cents(sale["discount"] or 0)
        try:
            ticket = compute_ticket([LineInput(to_cents(it["unit_price"]), it["quantity"], 0) for it, _ in lines], discount)
        except ValueError as exc:
            p.problems.append(f"sale {sale['id']}: {exc}")
            continue
        if ticket.total_cents != total_cents:
            p.problems.append(f"sale {sale['id']}: lines add up to {ticket.total_cents}, sale total is {total_cents}")
        for seq, ((it, sku_id), res) in enumerate(zip(lines, ticket.lines)):
            sku = sku_by_id.get(sku_id, {})
            p.sale_lines.append({
                "sale_id": sale["id"], "seq": seq, "sku_id": sku_id,
                "description": sku.get("name", f"inventory_item {it['inventory_item_id']}"),
                "category_id": sku.get("category_id", "single"), "game_id": sku.get("game_id"),
                "quantity": it["quantity"], "unit_shelf_cents": to_cents(it["unit_price"]),
                "line_discount_cents": 0, "ticket_discount_cents": res.ticket_discount_cents,
                "total_cents": res.total_cents, "tax_rate_bp": 0, "net_cents": res.net_cents, "tax_cents": res.tax_cents,
                "unit_cost_cents": sku.get("cost_cents"), "card_id": sku.get("card_id"),
                "condition": it["condition"], "finish": sku.get("finish")})
        p.sale_payments.append({"sale_id": sale["id"], "method": sale["payment_method"] or "cash",
                                "amount_cents": ticket.total_cents, "tendered_cents": None, "reference": None})
        year = str(sale["created_at"])[:4]
        year_seq[year] = year_seq.get(year, 0) + 1
        voided = (sale["notes"] or "").startswith("[VOIDED]")
        p.sale_headers[sale["id"]] = {
            "number": f"{year}-{year_seq[year]:06d}", "status": "voided" if voided else "completed",
            "subtotal_cents": ticket.subtotal_cents, "discount_cents": ticket.discount_cents,
            "net_cents": ticket.net_cents, "tax_cents": ticket.tax_cents, "total_cents": ticket.total_cents,
            "legacy": True}

    # Orders.
    old_orders_total = 0
    for order in _rows(conn, 'SELECT * FROM "order" ORDER BY id'):
        old_orders_total += to_cents(order["total"])
        lines_total = 0
        for oi in (x for x in order_items if x["order_id"] == order["id"]):
            sku_id = p.inventory_map.get(oi["inventory_item_id"]) if oi["inventory_item_id"] else p.product_map.get(oi["product_id"])
            if sku_id is None:
                p.problems.append(f"order {order['id']}: line {oi['id']} has no migrated SKU")
                continue
            unit = to_cents(oi["unit_price"])
            lines_total += unit * oi["quantity"]
            p.order_lines.append({"order_id": order["id"], "sku_id": sku_id, "description": oi["item_name"],
                                  "quantity": oi["quantity"], "unit_price_cents": unit, "picked": False})
        p.order_headers[order["id"]] = {"subtotal_cents": to_cents(order["subtotal"]), "total_cents": to_cents(order["total"])}
        if lines_total != to_cents(order["subtotal"]):
            p.problems.append(f"order {order['id']}: lines add up to {lines_total}, subtotal is {to_cents(order['subtotal'])}")

    # Trade-in lines → the SKU the cards went into.
    singles = {(s["card_id"], s["condition"], s["language"], s["finish"]): s["id"] for s in p.skus if s.get("card_id")}
    for ti in _rows(conn, "SELECT * FROM trade_in_item ORDER BY id"):
        key = (ti["card_id"], ti["condition"], ti["language"], "foil" if ti["is_foil"] else "normal")
        p.trade_in_items[ti["id"]] = {"sku_id": singles.get(key), "offered_price_cents": to_cents(ti["offered_price"])}
        if key not in singles:
            p.problems.append(f"trade_in_item {ti['id']}: no SKU for {key}")

    old_units = conn.execute(text("SELECT COALESCE(SUM(quantity), 0) FROM inventory_item")).scalar()
    old_prod_units = conn.execute(text("SELECT COALESCE(SUM(quantity), 0) FROM product WHERE quantity > 0")).scalar()
    p.report = {
        "singles": {"old_rows": conn.execute(text("SELECT COUNT(*) FROM inventory_item")).scalar(),
                    "old_units": old_units, "skus": sum(1 for s in p.skus if s["category_id"] == "single"),
                    "units": sum(s["quantity"] for s in p.skus if s["category_id"] == "single")},
        "products": {"old_stocked_rows": conn.execute(text("SELECT COUNT(*) FROM product WHERE quantity > 0")).scalar(),
                     "old_units": old_prod_units, "skus": sum(1 for s in p.skus if s["category_id"] != "single"),
                     "units": sum(s["quantity"] for s in p.skus if s["category_id"] != "single"),
                     "left_in_product_table": conn.execute(text("SELECT COUNT(*) FROM product")).scalar()
                     - sum(1 for s in p.skus if s["category_id"] != "single")},
        "reserved_units": sum(s["reserved_quantity"] for s in p.skus),
        "sales": {"count": len(p.sale_headers), "old_total_cents": old_sales_total,
                  "new_total_cents": sum(h["total_cents"] for h in p.sale_headers.values()),
                  "lines": len(p.sale_lines)},
        "orders": {"count": len(p.order_headers), "old_total_cents": old_orders_total,
                   "new_total_cents": sum(h["total_cents"] for h in p.order_headers.values()),
                   "lines": len(p.order_lines)},
        "trade_in_items": {"count": len(p.trade_in_items),
                           "linked": sum(1 for v in p.trade_in_items.values() if v["sku_id"])},
        "problems": len(p.problems),
    }
    return p


SKU_COLUMNS = ("id", "code", "category_id", "name", "game_id", "card_id", "condition", "language", "finish",
               "catalog_product_id", "shelf_price_cents", "cost_cents", "quantity", "reserved_quantity", "tracked",
               "available_online", "online_quantity", "image_url", "notes", "legacy_ref")


def _insert(conn: Connection, table: str, rows: list[dict], columns: tuple[str, ...] | None = None) -> None:
    if not rows:
        return
    cols = columns or tuple(rows[0])
    sql = f'INSERT INTO {table} ({", ".join(cols)}) VALUES ({", ".join(":" + c for c in cols)})'
    conn.execute(text(sql), [{c: r.get(c) for c in cols} for r in rows])


def apply_plan(conn: Connection, plan: Plan) -> None:
    for table in ("sku", "sale_line", "sale_payment", "order_line"):
        if conn.execute(text(f"SELECT COUNT(*) FROM {table}")).scalar():
            raise RuntimeError(f"{table} is not empty; the legacy copy runs once")
    _insert(conn, "sku", plan.skus, SKU_COLUMNS)
    _insert(conn, "sku_barcode", plan.barcodes)
    _insert(conn, "stock_movement", plan.movements)
    _insert(conn, "sale_line", plan.sale_lines)
    _insert(conn, "sale_payment", plan.sale_payments)
    _insert(conn, "order_line", plan.order_lines)


def report_json(plan: Plan) -> str:
    return json.dumps({"report": plan.report, "problems": plan.problems}, indent=2)
