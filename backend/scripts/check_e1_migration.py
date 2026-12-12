"""Dry-run the E1 legacy data copy on a COPY of a database and compare.

    python -m scripts.check_e1_migration [path/to/store.db]

Makes a consistent copy, migrates the copy to head, builds the plan, applies
it to the copy, re-checks the result and prints a report. The original file
is never written.
"""
import json
import sys
import tempfile
from pathlib import Path

from alembic import command
from alembic.config import Config
from sqlalchemy import create_engine, text

from app.db_tools import backup_database
from app.pos.legacy_migration import apply_plan, build_plan

BACKEND = Path(__file__).resolve().parent.parent
DEFAULT_DB = BACKEND / "data" / "store.db"


def check(db_path: Path) -> dict:
    with tempfile.TemporaryDirectory(prefix="e1-check-") as tmp:
        copy = backup_database(db_path, label="e1check", backup_dir=Path(tmp))
        cfg = Config(str(BACKEND / "alembic.ini"))
        cfg.set_main_option("script_location", str(BACKEND / "alembic"))
        cfg.set_main_option("sqlalchemy.url", f"sqlite:///{copy}")
        cfg.attributes["command"] = "check"  # no extra backup of the throwaway copy
        command.upgrade(cfg, "head")
        engine = create_engine(f"sqlite:///{copy}")
        try:
            with engine.begin() as conn:
                plan = build_plan(conn)
                apply_plan(conn, plan)
            with engine.connect() as conn:
                after = {
                    "sku_rows": conn.execute(text("SELECT COUNT(*) FROM sku")).scalar(),
                    "sku_units": conn.execute(text("SELECT SUM(quantity) FROM sku")).scalar(),
                    "movement_units": conn.execute(text("SELECT SUM(delta) FROM stock_movement")).scalar(),
                    "sale_line_total_cents": conn.execute(text("SELECT COALESCE(SUM(total_cents), 0) FROM sale_line")).scalar(),
                    "sale_payment_cents": conn.execute(text("SELECT COALESCE(SUM(amount_cents), 0) FROM sale_payment")).scalar(),
                    "order_line_cents": conn.execute(text("SELECT COALESCE(SUM(unit_price_cents * quantity), 0) FROM order_line")).scalar(),
                    "net_plus_tax_mismatches": conn.execute(text("SELECT COUNT(*) FROM sale_line WHERE net_cents + tax_cents != total_cents")).scalar(),
                }
        finally:
            engine.dispose()
    r = plan.report
    checks = {
        "single units unchanged": r["singles"]["old_units"] == r["singles"]["units"],
        "single rows unchanged": r["singles"]["old_rows"] == r["singles"]["skus"],
        "stocked product units unchanged": r["products"]["old_units"] == r["products"]["units"],
        "sale totals unchanged": r["sales"]["old_total_cents"] == r["sales"]["new_total_cents"] == after["sale_line_total_cents"] == after["sale_payment_cents"],
        "order totals unchanged": r["orders"]["old_total_cents"] == r["orders"]["new_total_cents"],
        "movements match stock": after["movement_units"] == after["sku_units"],
        "net + tax = total": after["net_plus_tax_mismatches"] == 0,
        "no problems": not plan.problems,
    }
    return {"report": r, "after": after, "checks": checks, "problems": plan.problems,
            "skus": [{k: s[k] for k in ("code", "name", "category_id", "quantity", "reserved_quantity",
                                         "shelf_price_cents", "cost_cents")} for s in plan.skus]}


def main(argv: list[str]) -> int:
    db = Path(argv[1]) if len(argv) > 1 else DEFAULT_DB
    out = check(db)
    print(json.dumps(out, indent=2, default=str))
    return 0 if all(out["checks"].values()) else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv))
