"""Fill a THROWAWAY database with online stock so the shop has something to show.

For screenshots and UI work only. Never point it at the real store:

    cp data/store.db /tmp/demo.db
    TCG_DATABASE_URL=sqlite+aiosqlite:////tmp/demo.db .venv/bin/uvicorn app.main:app --port 8010 &
    TCG_DATABASE_URL=sqlite+aiosqlite:////tmp/demo.db .venv/bin/python -m app.cli create-owner --name Demo --email demo@s7.mx --password demo-demo-123
    .venv/bin/python -m scripts.seed_shop_demo --api http://localhost:8010 --db /tmp/demo.db --email demo@s7.mx --password demo-demo-123

It refuses to run against data/store.db. Uses the Riftbound catalog (run the
TCGCSV sync first) and the public API, so it exercises the same code as staff.
"""
import argparse
import json
import sys
import urllib.error
import urllib.request
from pathlib import Path

try:  # the stdlib sqlite may be too old for the schema's partial indexes
    import pysqlite3 as sqlite3
except ImportError:  # pragma: no cover
    import sqlite3


TOKEN: str | None = None


def call(api: str, path: str, body: dict, method: str = "POST") -> dict:
    headers = {"Content-Type": "application/json", **({"Authorization": f"Bearer {TOKEN}"} if TOKEN else {})}
    req = urllib.request.Request(f"{api}/api/v1{path}", data=json.dumps(body).encode(), method=method, headers=headers)
    try:
        return json.load(urllib.request.urlopen(req))
    except urllib.error.HTTPError as exc:
        return {"error": exc.code, "detail": exc.read().decode()[:200]}


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--api", default="http://localhost:8010")
    ap.add_argument("--db", required=True, help="the throwaway DB the API is serving")
    ap.add_argument("--email", required=True, help="an owner account on that DB (python -m app.cli create-owner)")
    ap.add_argument("--password", required=True)
    args = ap.parse_args()
    if Path(args.db).resolve() == (Path(__file__).resolve().parents[1] / "data" / "store.db"):
        sys.exit("refusing to seed demo data into the real store database")

    global TOKEN
    login = call(args.api, "/public/auth/login", {"email": args.email, "password": args.password})
    TOKEN = login.get("token") or sys.exit(f"login failed: {login}")
    db = sqlite3.connect(args.db)
    cards = [r[0] for r in db.execute(
        "SELECT c.id FROM card c JOIN current_price p ON p.subject_type='card' AND p.subject_id=c.id "
        "WHERE c.game_id='riftbound' AND c.image_url_small IS NOT NULL AND c.delisted_at IS NULL "
        "GROUP BY c.id ORDER BY MAX(p.market_cents) DESC LIMIT 12")]
    products = [r[0] for r in db.execute(
        "SELECT id FROM catalog_product WHERE game_id='riftbound' AND image_url IS NOT NULL LIMIT 6")]
    if not cards:
        sys.exit("no Riftbound cards with prices; run the TCGCSV sync first")

    made = []
    for i, cid in enumerate(cards):
        made.append(call(args.api, "/skus", {"source": "card", "card_id": cid, "condition": "NM", "language": "en",
                                             "finish": "foil" if i % 3 == 0 else "normal", "quantity": [1, 2, 5, 8][i % 4],
                                             "shelf_price_cents": [35000, 12000, 8500, 4500, 2500][i % 5]}))
    # One card in several conditions, for the card detail page.
    for cond, fin, price in (("LP", "normal", 9000), ("MP", "normal", 6500), ("HP", "foil", 7000)):
        made.append(call(args.api, "/skus", {"source": "card", "card_id": cards[0], "condition": cond, "language": "en",
                                             "finish": fin, "quantity": 2, "shelf_price_cents": price}))
    for i, pid in enumerate(products):
        made.append(call(args.api, "/skus", {"source": "catalog_product", "catalog_product_id": pid,
                                             "quantity": [3, 1, 10][i % 3], "shelf_price_cents": [189900, 45000, 9900][i % 3]}))
    made.append(call(args.api, "/skus", {"category_id": "accessory", "name": "Dragon Shield Matte · Morado (100)",
                                         "shelf_price_cents": 29900, "quantity": 12}))
    ok = [m for m in made if "id" in m]
    for m in ok:
        call(args.api, f"/skus/{m['id']}", {"available_online": True, "online_quantity": m.get("quantity") or 1}, "PATCH")
    for key, value in {"store_address": "Av. Ejemplo 77, Col. Centro, CDMX",
                       "store_hours": "Mar–Vie 14:00–22:00\nSáb–Dom 12:00–22:00",
                       "store_whatsapp": "5215500000000", "store_instagram": "sectorseven.mx"}.items():
        call(args.api, f"/admin/settings/{key}", {"value": value}, "PATCH")
    call(args.api, "/tournaments", {"name": "Riftbound Weekly", "game_id": "riftbound", "format": "Constructed",
                                    "max_players": 24, "entry_fee_cents": 15000})
    print(json.dumps({"skus_online": len(ok), "failed": len(made) - len(ok), "detail_card": cards[0]}))


if __name__ == "__main__":
    main()
