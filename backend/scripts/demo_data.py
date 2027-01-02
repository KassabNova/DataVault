"""Demo data: a simulated year of Sector Seven, so every staff view looks like a running store.

    python -m scripts.demo_data seed      # snapshot the database, then simulate the last 365 days
    python -m scripts.demo_data status    # what was added
    python -m scripts.demo_data purge     # delete every row the seed added (the live app may keep running)
    python -m scripts.demo_data restore   # print how to go back to the snapshot taken before seeding

How it works
- Before anything, the database is copied to data/demo/before-demo-*.db (SQLite online backup).
- The simulation drives the real services (products, receipts, shifts, sales with points, returns, voids, trade-ins
  with cash or store credit, online orders and pickups, events and sign-ups, ludoteca visits) under a simulated clock:
  `datetime.utcnow()` / `datetime.now()` inside `app.*` return the simulated time, and every row's server-default
  timestamps are filled from it, so dates in every view are spread over the year.
- Every row it inserts is written to data/demo/manifest.json (table + primary key, in order); `purge` deletes them in
  reverse order. The daily stock-value snapshots are listed by day. Rows the live app writes meanwhile are untouched.
- Demo customers use `@demo.invalid` addresses (never delivered; app.email skips them) and the password
  `demo-sector-seven`. Emails sent during the seed go to data/demo/outbox/ only.
- The catalog, TCGCSV files and price history are read, never changed.
"""
from __future__ import annotations

import argparse
import asyncio
import importlib
import json
import os
import math
import pkgutil
import random
import sys
from collections import defaultdict
from contextlib import asynccontextmanager
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from zoneinfo import ZoneInfo

REAL_DATETIME = datetime
DATA = Path(__file__).resolve().parent.parent / "data"
DEMO = Path(os.environ.get("TCG_DEMO_DIR") or DATA / "demo")
MANIFEST = DEMO / "manifest.json"
EMAIL_DOMAIN = "demo.invalid"
PASSWORD = "demo-sector-seven"
TZ = ZoneInfo("America/Mexico_City")


# --- simulated clock -----------------------------------------------------------------------------------------------

class Clock:
    now = REAL_DATETIME.utcnow()


class SimDateTime(REAL_DATETIME):
    @classmethod
    def utcnow(cls):
        return Clock.now

    @classmethod
    def now(cls, tz=None):
        aware = Clock.now.replace(tzinfo=timezone.utc)
        return aware.astimezone(tz) if tz else aware.astimezone(timezone.utc).replace(tzinfo=None)

    @classmethod
    def today(cls):
        return cls.now()


def at_local(day: date, hh: int, mm: int = 0) -> REAL_DATETIME:
    """Naive UTC for a store-local wall time."""
    return REAL_DATETIME(day.year, day.month, day.day, hh, mm, tzinfo=TZ).astimezone(timezone.utc).replace(tzinfo=None)


def sqlite_savepoints() -> None:
    """pysqlite/aiosqlite need SQLAlchemy to own BEGIN for SAVEPOINT to work (SQLAlchemy docs recipe)."""
    from sqlalchemy import event
    from app.database import engine

    @event.listens_for(engine.sync_engine, "connect")
    def _connect(dbapi_connection, _rec):
        dbapi_connection.isolation_level = None
        cur = dbapi_connection.cursor()
        cur.execute("PRAGMA busy_timeout=120000")     # wait for the live app's jobs instead of failing
        cur.close()

    @event.listens_for(engine.sync_engine, "begin")
    def _begin(conn):
        conn.exec_driver_sql("BEGIN IMMEDIATE")     # take the write lock up front: no read-to-write deadlock with the live app


def install_clock() -> None:
    import app
    for m in pkgutil.walk_packages(app.__path__, "app."):
        try:
            importlib.import_module(m.name)
        except Exception:  # noqa: BLE001 - optional modules (hardware, etc.)
            pass
    for name, mod in list(sys.modules.items()):
        if name.startswith("app") and getattr(mod, "datetime", None) is REAL_DATETIME:
            mod.datetime = SimDateTime


# --- recording what we insert ---------------------------------------------------------------------------------------

class Recorder:
    rows: list[list] = []

    @classmethod
    def install(cls) -> None:
        from sqlalchemy import DateTime, event, inspect
        from sqlalchemy.orm import Session

        @event.listens_for(Session, "before_flush")
        def stamp(session, ctx, instances):           # server-default timestamps follow the simulated clock
            for obj in session.new:
                for attr in inspect(obj).mapper.column_attrs:
                    col = attr.columns[0]
                    if isinstance(col.type, DateTime) and col.server_default is not None and getattr(obj, attr.key) is None:
                        setattr(obj, attr.key, Clock.now)
            for obj in session.dirty:
                for attr in inspect(obj).mapper.column_attrs:
                    col = attr.columns[0]
                    if isinstance(col.type, DateTime) and col.onupdate is not None and session.is_modified(obj):
                        setattr(obj, attr.key, Clock.now)

        @event.listens_for(Session, "after_flush")
        def record(session, ctx):
            for obj in session.new:
                st = inspect(obj)
                table = st.mapper.local_table.name
                pk = [getattr(obj, c.key) for c in st.mapper.primary_key]
                cls.rows.append([table, pk])


# --- the store we simulate -----------------------------------------------------------------------------------------

FIRST = ["Ana", "Luis", "Carla", "Diego", "Sofía", "Jorge", "Mariana", "Iván", "Fernanda", "Ricardo", "Paola", "Emilio",
         "Valeria", "Óscar", "Daniela", "Rodrigo", "Ximena", "Andrés", "Regina", "Santiago", "Natalia", "Pablo", "Renata",
         "Héctor", "Camila", "Gael", "Lucía", "Mateo", "Alejandra", "Tomás", "Brenda", "Arturo", "Karla", "Uriel", "Itzel",
         "Bruno", "Fátima", "Joel", "Montse", "Leo"]
LAST = ["García", "Hernández", "López", "Martínez", "González", "Pérez", "Rodríguez", "Sánchez", "Ramírez", "Cruz", "Flores",
        "Gómez", "Morales", "Vázquez", "Jiménez", "Reyes", "Díaz", "Torres", "Gutiérrez", "Ruiz", "Mendoza", "Aguilar",
        "Ortiz", "Castillo", "Navarro", "Chávez", "Ríos", "Salazar", "Orozco", "Villa"]

ACCESSORIES = [  # name, price, cost, weight
    ("Dragon Shield Matte · Negro (100)", 28000, 16000, 6), ("Dragon Shield Matte · Morado (100)", 28000, 16000, 5),
    ("Dragon Shield Matte · Azul (100)", 28000, 16000, 4), ("Dragon Shield Perfect Fit (100)", 19000, 10500, 5),
    ("Ultra Pro Eclipse · Negro (100)", 22000, 12000, 4), ("KMC Hyper Matte (80)", 26000, 14500, 3),
    ("Micas Riftbound oficiales (65)", 25000, 14000, 5), ("Toploaders 35pt (25)", 6500, 2800, 6),
    ("Deck box Ultimate Guard Boulder 100+", 24000, 13000, 4), ("Deck box Gamegenic Squire", 52000, 30000, 2),
    ("Deck box Dragon Shield Strongbox", 18000, 9500, 3), ("Carpeta 9 bolsillos Ultra Pro", 45000, 25000, 2),
    ("Carpeta Vault X 12 bolsillos", 72000, 41000, 2), ("Playmat Sector Seven", 45000, 18000, 3),
    ("Playmat Ultra Pro Stitched", 55000, 31000, 2), ("Dados d20 spindown", 12000, 4500, 3),
    ("Set de dados Chessex", 22000, 11000, 2), ("Contadores de vida (pack)", 9000, 3500, 2),
    ("Binder Dragon Shield Card Codex", 85000, 52000, 1), ("Folios Ultra Pro 9 bolsillos (10)", 7000, 3000, 3),
]
HOBBY = [("Pintura Citadel Base", 9500, 5200, 2), ("Pintura Citadel Layer", 9500, 5200, 2), ("Pincel Army Painter", 14000, 7500, 1),
         ("Primer spray negro", 32000, 19000, 1)]
BOARD_GAMES = [("Catan", 129900, 82000, 2), ("Carcassonne", 89900, 56000, 2), ("Ticket to Ride", 139900, 90000, 1),
               ("Azul", 99900, 62000, 2), ("Dixit", 89900, 55000, 2), ("Codenames", 49900, 29000, 3),
               ("Wingspan", 179900, 118000, 1), ("Exploding Kittens", 44900, 26000, 3), ("UNO", 19900, 10500, 4),
               ("Splendor", 89900, 56000, 1), ("7 Wonders", 149900, 97000, 1), ("King of Tokyo", 109900, 70000, 1),
               ("Dobble", 34900, 19000, 3), ("Jenga", 29900, 16000, 2), ("Pandemic", 129900, 84000, 1),
               ("Coup", 34900, 19000, 2), ("Sushi Go!", 29900, 16000, 3), ("Terraforming Mars", 199900, 135000, 0.4),
               ("Gloomhaven: Jaws of the Lion", 219900, 150000, 0.3), ("Root", 209900, 142000, 0.3)]
DRINKS = [("Coca-Cola 600 ml", 3000, 1500, 14, "drink"), ("Agua 600 ml", 2000, 700, 9, "drink"), ("Monster 473 ml", 4500, 2600, 8, "drink"),
          ("Café americano", 4000, 900, 6, "drink"), ("Jarritos", 2500, 1100, 5, "drink"), ("Red Bull 250 ml", 4800, 2900, 4, "drink"),
          ("Papas Sabritas", 2500, 1300, 9, "snack"), ("Takis", 2500, 1300, 8, "snack"), ("Mazapán", 1000, 450, 6, "snack"),
          ("Galletas Emperador", 2200, 1100, 4, "snack"), ("Cacahuates japoneses", 2000, 900, 4, "snack"),
          ("Sándwich", 6500, 3000, 3, "food"), ("Hot dog", 4500, 1800, 3, "food")]
# Events: (weekday Mon=0, game, title, hour local, fee cents, capacity, kind, first week)
WEEKLY_EVENTS = [(4, "riftbound", "Riftbound · Nexus Night", 19, 10000, 24, "tournament", 200),
                 (2, "mtg", "Magic · Commander casual", 18, 5000, 20, "casual", 300)]
MONTHLY_EVENTS = [(5, "mtg", "Magic · Presentación", 16, 70000, 32, "release"), (6, "pokemon", "Pokémon · Liga mensual", 15, 8000, 24, "league")]


class Sim:
    @asynccontextmanager
    async def sp(self):
        """A savepoint: a failed step undoes only itself (and its manifest rows), not the whole day."""
        mark = len(Recorder.rows)
        nested = await self.db.begin_nested()
        try:
            yield
            await nested.commit()
        except BaseException:
            await nested.rollback()
            del Recorder.rows[mark:]
            raise

    def __init__(self, db, rng: random.Random, start: date, days: int, staff_id: int):
        self.db, self.rng, self.start, self.days, self.staff = db, rng, start, days, staff_id
        self.skus: dict[int, dict] = {}            # sku id -> {weight, category, restock, cost, online}
        self.pending_intro: list[tuple[date, dict]] = []
        self.customers: list[dict] = []             # {id, weight, games, joined}
        self.open_orders: list[tuple[int, date]] = []
        self.recent_sales: list[int] = []
        self.counts = defaultdict(int)
        self.trade_pool: list[tuple[str, str, int]] = []  # (card_id, finish, market usd cents)
        self.stock_value_days: list[str] = []
        self.entry_sku: dict[str, int] = {}
        self.events_today: dict[date, list] = defaultdict(list)

    # ---- helpers ----
    def local_day(self, i: int) -> date:
        return self.start + timedelta(days=i)

    def growth(self, i: int) -> float:
        """The store grows over the year; December and new-set weeks are busier."""
        d = self.local_day(i)
        g = 0.55 + 0.6 * (i / self.days)
        if d.month == 12:
            g *= 1.35
        if d.month in (7, 8):
            g *= 1.1
        return g

    def pick_weighted(self, items, weight):
        total = sum(weight(x) for x in items)
        if total <= 0:
            return None
        r = self.rng.uniform(0, total)
        for x in items:
            r -= weight(x)
            if r <= 0:
                return x
        return items[-1]

    # ---- catalog ----
    async def plan_products(self) -> None:
        from sqlalchemy import text
        db, rng = self.db, self.rng
        taken = {r[0] for r in (await db.execute(text("SELECT card_id FROM sku WHERE card_id IS NOT NULL"))).all()}
        taken_p = {r[0] for r in (await db.execute(text("SELECT catalog_product_id FROM sku WHERE catalog_product_id IS NOT NULL"))).all()}
        plan = []
        sealed_per_game = {"riftbound": 22, "mtg": 45, "pokemon": 40, "lorcana": 16, "onepiece": 12, "yugioh": 10, "fab": 5}
        for game, n in sealed_per_game.items():
            rows = (await db.execute(text(
                "SELECT p.id, p.product_type, cp.market_cents FROM catalog_product p JOIN current_price cp "
                "ON cp.subject_type='product' AND cp.subject_id=p.id AND cp.source='tcgcsv' "
                "WHERE p.game_id=:g AND p.product_type IN ('box','pack','bundle','deck') AND cp.market_cents BETWEEN 300 AND 40000 "
                "AND p.delisted_at IS NULL ORDER BY p.tcgplayer_id DESC LIMIT :n"), {"g": game, "n": n * 3})).all()
            rows = [r for r in rows if r[0] not in taken_p]
            chosen = sorted(rng.sample(rows, min(n, len(rows))), key=lambda r: r[0])
            for pid, ptype, usd in chosen:
                w = {"pack": 10, "deck": 3, "bundle": 2, "box": 1.2}[ptype] * (2.2 if game == "riftbound" else 1)
                qty = {"pack": 36, "deck": 6, "bundle": 4, "box": 3}[ptype]
                plan.append({"kind": "sealed", "product_id": pid, "weight": w, "restock": qty, "usd": usd, "game": game,
                             "online": True})
        singles_per_game = {"riftbound": 80, "mtg": 85, "pokemon": 40, "lorcana": 15}
        for game, n in singles_per_game.items():
            rows = (await db.execute(text(
                "SELECT cp.subject_id, cp.finish, cp.market_cents FROM current_price cp JOIN card c ON c.id=cp.subject_id "
                "WHERE cp.subject_type='card' AND cp.source='tcgcsv' AND c.game_id=:g AND cp.market_cents BETWEEN 80 AND 9000 "
                "AND cp.finish IN ('normal','foil') ORDER BY random() LIMIT :n"), {"g": game, "n": n * 6})).all()
            rows = [r for r in rows if r[0] not in taken]
            seen = set()
            for cid, fin, usd in rows:
                if cid in seen:
                    continue
                seen.add(cid)
                if len(seen) <= n:
                    w = 0.5 + min(3.0, 1500 / max(usd, 100))         # cheap cards move faster
                    plan.append({"kind": "single", "card_id": cid, "finish": fin, "weight": w * (1.6 if game == "riftbound" else 1),
                                 "restock": 0, "usd": usd, "game": game, "online": True})
                else:
                    self.trade_pool.append((cid, fin, usd))
        for name, price, cost, w in ACCESSORIES:
            plan.append({"kind": "scratch", "category": "accessory", "name": name, "price": price, "cost": cost, "weight": w, "restock": 6, "online": True})
        for name, price, cost, w in HOBBY:
            plan.append({"kind": "scratch", "category": "hobby", "name": name, "price": price, "cost": cost, "weight": w, "restock": 4, "online": False})
        for name, price, cost, w in BOARD_GAMES:
            plan.append({"kind": "scratch", "category": "board_game", "name": name, "price": price, "cost": cost, "weight": w * 0.6, "restock": 2, "online": True})
        for name, price, cost, w, cat in DRINKS:
            plan.append({"kind": "scratch", "category": cat, "name": name, "price": price, "cost": cost, "weight": w, "restock": 24, "online": False})
        # 60 % is there on day one; the rest arrives over the year (new sets later), in catalog order
        rng.shuffle(plan)
        for i, p in enumerate(plan):
            if p["kind"] in ("sealed", "single") and rng.random() < 0.45:
                day = self.local_day(rng.randint(min(14, self.days // 3), max(self.days // 3 + 1, self.days - 7)))
            elif p["kind"] == "scratch" and rng.random() < 0.2:
                day = self.local_day(rng.randint(min(14, self.days // 3), max(self.days // 3 + 1, self.days - 30)))
            else:
                day = self.start
            self.pending_intro.append((day, p))
        self.pending_intro.sort(key=lambda x: x[0])

    async def introduce(self, day: date) -> None:
        from app.services import inventory
        from app.services import skus as sku_svc
        while self.pending_intro and self.pending_intro[0][0] <= day:
            _, p = self.pending_intro.pop(0)
            try:
                await self._make(p)
            except Exception as exc:  # noqa: BLE001 - a catalog row that can't become a SKU is skipped
                self.counts["skipped_products"] += 1
                if self.counts["skipped_products"] < 8:
                    print("  skip product:", type(exc).__name__, str(exc)[:80])
            continue

    async def _make(self, p: dict) -> None:
        from app.services import inventory
        from app.services import skus as sku_svc
        async with self.sp():
            if True:
                if p["kind"] == "sealed":
                    s = await sku_svc.create_sku(self.db, {"source": "catalog_product", "catalog_product_id": p["product_id"],
                                                           "category_id": "sealed", "available_online": p["online"]})
                    sug = await sku_svc.price_suggestion(self.db, s)
                    s.shelf_price_cents = sug.get("shelf_price_cents") or round(p["usd"] * 20 * 1.16 / 100) * 100
                    cost = int(s.shelf_price_cents / 1.16 * self.rng.uniform(0.62, 0.72))
                    await inventory.receive(self.db, s.id, p["restock"], unit_cost_cents=cost, ref_type="demo")
                elif p["kind"] == "single":
                    qty = self.rng.choice([1, 1, 1, 2, 2, 3, 4])
                    s = await sku_svc.add_single_stock(self.db, p["card_id"], 0, finish=p["finish"])
                    sug = await sku_svc.price_suggestion(self.db, s)
                    if not sug.get("available"):
                        raise ValueError("no market price")
                    s.shelf_price_cents, s.available_online = sug["shelf_price_cents"], True
                    cost = int(s.shelf_price_cents / 1.16 * self.rng.uniform(0.45, 0.6))
                    await inventory.receive(self.db, s.id, qty, unit_cost_cents=cost, ref_type="demo")
                else:
                    s = await sku_svc.create_sku(self.db, {"source": "scratch", "category_id": p["category"], "name": p["name"],
                                                           "shelf_price_cents": p["price"], "available_online": p["online"],
                                                           "quick_button": p["category"] in ("drink", "snack")})
                    cost = p["cost"]
                    if s.tracked:
                        await inventory.receive(self.db, s.id, p["restock"], unit_cost_cents=cost, ref_type="demo")
                    else:
                        s.cost_cents = cost
        self.skus[s.id] = {"weight": p["weight"] * self.rng.lognormvariate(0, 0.6), "category": s.category_id,
                           "restock": p["restock"], "cost": cost, "online": p["online"], "game": s.game_id}
        self.counts["products"] += 1

    async def restock(self) -> None:
        from app.models.sku import Sku
        from app.services import inventory
        for sid, meta in self.skus.items():
            if not meta["restock"]:
                continue
            s = await self.db.get(Sku, sid)
            if s.tracked and s.quantity <= max(1, meta["restock"] // 4) and meta["weight"] > 0.6 and self.rng.random() < 0.8:
                await inventory.receive(self.db, sid, meta["restock"], unit_cost_cents=meta["cost"], ref_type="demo")
                self.counts["receipts"] += 1

    async def sync_online(self) -> None:
        from app.models.sku import Sku
        for sid, meta in self.skus.items():
            if meta["online"]:
                s = await self.db.get(Sku, sid)
                s.online_quantity = max(0, s.quantity - s.reserved_quantity)

    # ---- people ----
    async def new_customer(self) -> None:
        from app.models.customer import Customer
        from app.services import accounts
        n = len(self.customers) + 1
        first, last = self.rng.choice(FIRST), self.rng.choice(LAST)
        addr = f"demo{n:03d}.{first.lower()}@{EMAIL_DOMAIN}".encode("ascii", "ignore").decode()
        sess = await accounts.register_customer(self.db, f"{first} {last}", addr, PASSWORD,
                                                marketing_opt_in=self.rng.random() < 0.55)
        c = sess.account
        if self.rng.random() < 0.8:
            c.email_verified_at = Clock.now
        if self.rng.random() < 0.6:
            c.birthday_month, c.birthday_day = self.rng.randint(1, 12), self.rng.randint(1, 28)
        games = self.rng.sample(["riftbound", "riftbound", "mtg", "mtg", "pokemon", "lorcana", "onepiece"], k=self.rng.choice([1, 1, 2]))
        self.customers.append({"id": c.id, "weight": self.rng.paretovariate(1.3), "games": set(games)})
        self.counts["customers"] += 1

    def pick_customer(self):
        return self.pick_weighted(self.customers, lambda c: c["weight"]) if self.customers else None

    # ---- selling ----
    async def in_stock(self):
        from sqlalchemy import select
        from app.models.sku import Sku
        ids = list(self.skus)
        rows = (await self.db.execute(select(Sku.id, Sku.quantity, Sku.reserved_quantity, Sku.tracked, Sku.shelf_price_cents)
                                      .where(Sku.id.in_(ids), Sku.active.is_(True)))).all()
        return [(r.id, (r.quantity - r.reserved_quantity) if r.tracked else 99) for r in rows if r.shelf_price_cents]

    async def sale(self, customer=None, lines=None, note=None, order_id=None) -> int | None:
        from app.models.customer import Customer
        from app.services import inventory, loyalty
        from app.services import sales as S
        rng = self.rng
        if lines is None:
            stock = [x for x in await self.in_stock() if x[1] > 0]
            lines, used = [], set()
            for _ in range(rng.choice([1, 1, 1, 2, 2, 3])):
                pick = self.pick_weighted([x for x in stock if x[0] not in used], lambda x: self.skus[x[0]]["weight"])
                if pick is None:
                    break
                used.add(pick[0])
                cat = self.skus[pick[0]]["category"]
                q = 1 if cat not in ("sealed", "drink", "snack") else min(pick[1], rng.choice([1, 1, 1, 2, 3]))
                lines.append(S.LineRequest(sku_id=pick[0], quantity=max(1, q)))
        if not lines:
            return None
        cid = customer["id"] if customer else None
        kw = {}
        c = await self.db.get(Customer, cid) if cid else None
        try:
            # price it first, then choose how it is paid
            from app.models.sku import Sku
            total = 0
            for ln in lines:
                total += ln.quantity * (ln.unit_shelf_cents if ln.unit_shelf_cents is not None else (await self.db.get(Sku, ln.sku_id)).shelf_price_cents)
            redeem = 0
            if c and c.points_balance_cents >= 5000 and rng.random() < 0.2:
                r = await loyalty.rules(self.db)
                step = max(1, r["redeem_step"]) * 100          # the step is in points; balances are in cents
                cap = total * r["redeem_max_pct"] // 100
                redeem = min(c.points_balance_cents, cap) // step * step
                if redeem > 0:
                    code = "123456"
                    loyalty._codes[c.id] = (code, Clock.now + timedelta(minutes=10))
                    kw.update(points_redeem_cents=redeem, redeem_code=code)
            due = total - redeem     # tax is included in shelf prices, so this is the ticket total
            if c and c.credit_balance_cents >= due and due > 0 and rng.random() < 0.55:
                pays = [S.PaymentRequest("store_credit", due)]
            else:
                m = rng.choices(["cash", "card", "transfer"], [44, 46, 10])[0]
                tendered = int(math.ceil(due / 10000) * 10000) if m == "cash" and rng.random() < 0.6 else None
                pays = [S.PaymentRequest(m, due, tendered_cents=tendered)]
            try:
                async with self.sp():
                    sale = await S.complete_sale(self.db, lines, pays, staff_user_id=self.staff, customer_id=cid, notes=note,
                                                 order_id=order_id, **kw)
            except S.SaleError as exc:       # tax rounding after a points discount: pay the exact total
                import re
                m_ = re.search(r"must equal the total \((\d+)\)", str(exc))
                if not m_:
                    raise
                if kw.get("redeem_code"):
                    loyalty._codes[c.id] = (kw["redeem_code"], Clock.now + timedelta(minutes=10))
                p0, exact = pays[0], int(m_.group(1))
                pays = [S.PaymentRequest(p0.method, exact, tendered_cents=max(p0.tendered_cents, exact) if p0.tendered_cents else None)]
                async with self.sp():
                    sale = await S.complete_sale(self.db, lines, pays, staff_user_id=self.staff, customer_id=cid, notes=note,
                                                 order_id=order_id, **kw)
        except (S.SaleError, S.TotalMismatch, inventory.InventoryError) as exc:
            self.counts["sale_errors"] += 1
            if self.counts["sale_errors"] < 6:
                print("  sale skipped:", str(exc)[:100])
            return None
        self.counts["sales"] += 1
        self.recent_sales.append(sale.id)
        self.recent_sales = self.recent_sales[-200:]
        return sale.id

    async def maybe_return_or_void(self) -> None:
        from app.models.sale import Sale
        from app.models.sku import SaleLine
        from app.services import returns as R
        from app.services import sales as S
        from sqlalchemy import select
        if not self.recent_sales:
            return
        if self.rng.random() < 0.012:
            sid = self.rng.choice(self.recent_sales[-40:])
            sale = await self.db.get(Sale, sid)
            if sale.status != "completed":
                return
            line = (await self.db.execute(select(SaleLine).where(SaleLine.sale_id == sid))).scalars().first()
            if line is None or line.category_id in ("drink", "snack", "food", "service", "event"):
                return
            try:
              async with self.sp():
                await R.create_return(self.db, sale, [R.ReturnLineRequest(line.id, 1, restock=True)],
                                      "store_credit" if sale.customer_id and self.rng.random() < 0.4 else "card",
                                      self.rng.choice(["Cambió de opinión", "Venía dañado", "Se equivocó de producto"]),
                                      self.staff, is_owner=True)
              self.counts["returns"] += 1
            except Exception as exc:  # noqa: BLE001
                self.counts["return_errors"] += 1
                if self.counts["return_errors"] < 4:
                    print("  return skipped:", str(exc)[:100])
        elif self.rng.random() < 0.004:
            sale = await self.db.get(Sale, self.recent_sales[-1])
            if sale.status == "completed":
                try:
                    async with self.sp():
                        await S.void_sale(self.db, sale, "Cobro duplicado", self.staff)
                    self.counts["voids"] += 1
                except Exception:  # noqa: BLE001
                    pass

    # ---- other flows ----
    async def trade_in(self) -> None:
        from app.services import trade_ins as T
        c = self.pick_customer() if self.rng.random() < 0.75 else None
        cards = self.rng.sample(self.trade_pool, k=min(len(self.trade_pool), self.rng.randint(2, 9)))
        lines = [T.LineIn(card_id=cid, quantity=self.rng.choice([1, 1, 2]), condition=self.rng.choice(["NM", "NM", "NM", "LP", "MP"]),
                          finish=fin) for cid, fin, _ in cards]
        try:
          async with self.sp():
            t = await T.create_draft(self.db, self.staff)
            fields = {"customer_id"} if c else {"seller_name"}
            await T.update_draft(self.db, t, lines, customer_id=c["id"] if c else None,
                                 seller_name=None if c else f"{self.rng.choice(FIRST)} (sin cuenta)", fields=fields)
            payout = "credit" if c and self.rng.random() < 0.45 else ("transfer" if self.rng.random() < 0.15 else "cash")
            if payout == "cash":
                from app.services import shifts
                cur = await shifts.current(self.db)
                if cur is None or await shifts.expected_cash(self.db, cur) < t.cash_offer_cents:
                    payout = "transfer"
            if t.cash_offer_cents <= 0:
                raise ValueError("sin oferta")
            await T.accept(self.db, t, payout, self.staff, flags_checked=True)
        except Exception as exc:  # noqa: BLE001
            self.counts["trade_errors"] += 1
            if self.counts["trade_errors"] < 5:
                print("  trade-in skipped:", str(exc)[:120])
            return
        from app.models.scan import TradeInItem
        from sqlalchemy import select
        for item in (await self.db.execute(select(TradeInItem).where(TradeInItem.trade_in_id == t.id))).scalars():
            if item.sku_id and item.sku_id not in self.skus:
                self.skus[item.sku_id] = {"weight": self.rng.uniform(0.4, 2.0), "category": "single", "restock": 0,
                                          "cost": item.offered_price_cents, "online": True, "game": None}
                from app.models.sku import Sku
                s = await self.db.get(Sku, item.sku_id)
                s.available_online = True
        self.counts["trade_ins"] += 1

    async def online_order(self, day: date) -> None:
        from app.models.order import Order
        from app.models.sku import OrderLine, Sku
        from app.services import inventory
        c = self.pick_customer()
        if c is None:
            return
        stock = [x for x in await self.in_stock() if x[1] > 0 and self.skus[x[0]]["online"]]
        picks = []
        for _ in range(self.rng.choice([1, 1, 2, 3])):
            p = self.pick_weighted([x for x in stock if x not in picks], lambda x: self.skus[x[0]]["weight"])
            if p:
                picks.append(p)
        if not picks:
            return
        pickup = day + timedelta(days=self.rng.choice([1, 1, 2, 3, 5]))
        lines = [(await self.db.get(Sku, p[0]), 1) for p in picks]
        subtotal = sum(s.shelf_price_cents * q for s, q in lines)
        o = Order(customer_id=c["id"], status="pending", subtotal_cents=subtotal, total_cents=subtotal, pickup_date=pickup.isoformat(),
                  pickup_time=self.rng.choice([None, "17:00", "18:00", "19:00"]))
        self.db.add(o)
        await self.db.flush()
        for s, q in lines:
            await inventory.reserve(self.db, s.id, q, ref_type="order", ref_id=o.id)
            self.db.add(OrderLine(order_id=o.id, sku_id=s.id, description=s.name, quantity=q, unit_price_cents=s.shelf_price_cents))
        self.open_orders.append((o.id, pickup))
        self.counts["orders"] += 1

    async def handle_orders(self, day: date) -> None:
        from sqlalchemy import select
        from app.models.order import Order
        from app.models.sku import OrderLine
        from app.services import online_orders
        from app.services import sales as S
        keep = []
        for oid, pickup in self.open_orders:
            o = await self.db.get(Order, oid)
            if day == pickup - timedelta(days=1) or (day >= pickup and o.status == "pending"):
                o.status = "ready"
            if day < pickup:
                keep.append((oid, pickup))
                continue
            if self.rng.random() < 0.08 or day > pickup + timedelta(days=6):
                o.status = "cancelled"
                await online_orders.release(self.db, o)
                self.counts["orders_cancelled"] += 1
                continue
            if self.rng.random() < 0.7:     # most come the day they said, the rest a bit later
                lines = (await self.db.execute(select(OrderLine).where(OrderLine.order_id == oid))).scalars().all()
                cust = next((c for c in self.customers if c["id"] == o.customer_id), None)
                sid = await self.sale(cust, [S.LineRequest(sku_id=l.sku_id, quantity=l.quantity, unit_shelf_cents=l.unit_price_cents) for l in lines],
                                      note=f"Pedido #{oid}", order_id=oid)
                if sid:
                    for l in lines:
                        l.picked = True
                    o.status, o.sale_id, o.payment_status, o.payment_method = "picked_up", sid, "paid", "card"
                    self.counts["orders_picked_up"] += 1
                    continue
            keep.append((oid, pickup))
        self.open_orders = keep

    async def plan_events(self, i: int) -> None:
        """Create next week's events (with sign-ups) a week ahead, like the staff would."""
        from app.models.event import Event
        from app.services import signups
        d = self.local_day(i + 7)
        if d >= self.local_day(self.days):
            return
        todo = [(g, t, h, fee, cap, kind) for wd, g, t, h, fee, cap, kind, first in WEEKLY_EVENTS if d.weekday() == wd and i >= first]
        todo += [(g, t, h, fee, cap, kind) for wd, g, t, h, fee, cap, kind in MONTHLY_EVENTS if d.weekday() == wd and 8 <= d.day <= 14]
        for game, title, hour, fee, cap, kind in todo:
            starts = at_local(d, hour)
            e = Event(title=title, kind=kind, game_id=game, capacity=cap, entry_fee_cents=fee, starts_at=starts,
                      ends_at=starts + timedelta(hours=4), status="scheduled", space_id=1, signup_mode="tournament",
                      summary="Evento de la demo", entry_sku_id=await self.entry(game, title, fee))
            self.db.add(e)
            await self.db.flush()
            fans = [c for c in self.customers if game in c["games"]]
            self.rng.shuffle(fans)
            for c in fans[: min(len(fans), int(cap * self.rng.uniform(0.5, 1.15)))]:
                from app.models.customer import Customer
                await signups.sign_up(self.db, e, customer=await self.db.get(Customer, c["id"]), by_staff=True)
            self.events_today[d].append(e.id)
            self.counts["events"] += 1

    async def entry(self, game, title, fee) -> int:
        from app.services import skus as sku_svc
        key = title
        if key not in self.entry_sku:
            s = await sku_svc.create_sku(self.db, {"source": "scratch", "category_id": "event", "name": f"Inscripción {title}",
                                                   "shelf_price_cents": fee, "game_id": game})
            self.entry_sku[key] = s.id
            self.skus[s.id] = {"weight": 0, "category": "event", "restock": 0, "cost": 0, "online": False, "game": game}
        return self.entry_sku[key]

    async def run_events(self, day: date) -> None:
        from sqlalchemy import select
        from app.models.event import Event, EventSignup
        from app.services import sales as S
        for eid in self.events_today.pop(day, []):
            e = await self.db.get(Event, eid)
            Clock.now = e.starts_at - timedelta(minutes=30)
            rows = (await self.db.execute(select(EventSignup).where(EventSignup.event_id == eid, EventSignup.status == "signed_up"))).scalars().all()
            for s in rows:
                if self.rng.random() < 0.82:
                    s.status = "attended"
                    if e.entry_fee_cents:
                        cust = next((c for c in self.customers if c["id"] == s.customer_id), None)
                        lines = [S.LineRequest(sku_id=e.entry_sku_id, quantity=1)]
                        if self.rng.random() < 0.35:
                            drink = [sid for sid, m in self.skus.items() if m["category"] == "drink"]
                            if drink:
                                lines.append(S.LineRequest(sku_id=self.rng.choice(drink), quantity=1))
                        await self.sale(cust, lines, note=e.title)
                else:
                    s.status = "cancelled" if self.rng.random() < 0.4 else "signed_up"

    async def ludoteca(self, day: date) -> None:
        from app.models.library import LibraryVisit
        from app.routers.library import access_skus
        from app.services import sales as S
        access, _ = await access_skus(self.db)
        if access.id not in self.skus:
            self.skus[access.id] = {"weight": 0, "category": "service", "restock": 0, "cost": 0, "online": False, "game": None}
        for _ in range(self.rng.choice([0, 1, 2, 2, 3, 4] if day.weekday() >= 5 else [0, 0, 1, 1, 2])):
            people = self.rng.choice([2, 2, 3, 4, 4, 5, 6])
            c = self.pick_customer() if self.rng.random() < 0.6 else None
            opened = at_local(day, self.rng.randint(14, 19), self.rng.choice([0, 15, 30, 45]))
            Clock.now = opened
            sid = await self.sale(c, [S.LineRequest(sku_id=access.id, quantity=people)], note="Ludoteca")
            v = LibraryVisit(date=day, people=people, customer_id=c["id"] if c else None, sale_id=sid,
                             table_label=f"Mesa {self.rng.randint(1, 6)}", opened_at=opened,
                             closed_at=opened + timedelta(hours=self.rng.choice([2, 3, 3, 4])))
            self.db.add(v)
            self.counts["ludoteca_visits"] += 1

    async def stock_alerts(self) -> None:
        from app.models.customer import StockAlert
        from app.models.card import Card
        for c in self.rng.sample(self.customers, k=min(25, len(self.customers))):
            cid, fin, usd = self.rng.choice(self.trade_pool)
            card = await self.db.get(Card, cid)
            if card is None:
                continue
            self.db.add(StockAlert(customer_id=c["id"], card_id=cid, finish=fin, game_id=card.game_id,
                                   max_price_cents=None if self.rng.random() < 0.6 else int(usd * 25)))
            self.counts["stock_alerts"] += 1

    # ---- the day ----
    async def day(self, i: int) -> None:
        from app.services import analytics, shifts
        d = self.local_day(i)
        Clock.now = at_local(d, 11, 30)
        await self.introduce(d)
        if d.weekday() == 0:
            await self.restock()
        Clock.now = at_local(d, 12, 0)
        await shifts.open_shift(self.db, 100000, self.staff)
        for _ in range(self.rng.choices([0, 1, 2], [62, 30, 8])[0] if i > 3 else 6):
            await self.new_customer()
        await self.plan_events(i)
        await self.handle_orders(d)
        base = [3, 4, 5, 5, 8, 11, 8][d.weekday()]
        n = max(1, int(self.rng.gauss(base * self.growth(i), 2)))
        minutes = sorted(self.rng.randint(0, 9 * 60 + 30) for _ in range(n))
        for k, m in enumerate(minutes):
            Clock.now = at_local(d, 12) + timedelta(minutes=m, seconds=self.rng.randint(0, 59))
            c = self.pick_customer() if self.rng.random() < min(0.65, 0.3 + i / 800) else None
            await self.sale(c)
            await self.maybe_return_or_void()
        if self.rng.random() < 0.25 * self.growth(i):
            Clock.now = at_local(d, self.rng.randint(13, 20))
            await self.trade_in()
        for _ in range(self.rng.choices([0, 1, 2], [60, 32, 8])[0]):
            Clock.now = at_local(d, self.rng.randint(8, 23) if self.rng.random() < 0.9 else 1)
            await self.online_order(d)
        await self.ludoteca(d)
        await self.run_events(d)
        if self.rng.random() < 0.08:
            Clock.now = at_local(d, 16)
            await shifts.add_movement(self.db, -self.rng.choice([15000, 20000, 35000]),
                                      self.rng.choice(["Hielo y vasos", "Limpieza", "Garrafones"]), self.staff)
        Clock.now = at_local(d, 21, 45)
        cur = await shifts.current(self.db)
        expected = await shifts.expected_cash(self.db, cur)
        diff = self.rng.choice([0] * 12 + [-5000, -2000, 1000, 2000])
        await shifts.close_shift(self.db, expected + diff, self.staff, notes="Diferencia revisada" if diff else None)
        await self.sync_online()
        Clock.now = at_local(d, 23, 30)
        await self.db.flush()
        if d.isoformat() not in self.existing_snapshots:
            await analytics.snapshot_stock_value(self.db, d)
            self.stock_value_days.append(d.isoformat())
        await self.db.commit()


async def seed(days: int, seed_value: int) -> None:
    if MANIFEST.exists():
        sys.exit(f"Ya hay datos de demo ({MANIFEST}). Corre `purge` antes de sembrar otra vez.")
    DEMO.mkdir(parents=True, exist_ok=True)
    from app.config import settings
    from app.db_tools import backup_database
    db_path = Path(settings.database_url.split("///", 1)[1])
    snap = backup_database(db_path, label="before-demo", backup_dir=DEMO, keep=3)
    print("snapshot:", snap)
    sqlite_savepoints()
    install_clock()
    Recorder.install()
    from app import email as mail
    mail.use_sender(mail.FileSender(DEMO / "outbox"))
    from sqlalchemy import text
    from app.database import async_session
    from app.store_time import today
    real_today = REAL_DATETIME.now(TZ).date()
    start = real_today - timedelta(days=days)
    Clock.now = at_local(start, 9)
    async with async_session() as db:
        staff = (await db.execute(text("SELECT id FROM staff_user ORDER BY (role = 'owner'), id LIMIT 1"))).scalar()
        if (await db.execute(text("SELECT count(*) FROM shift WHERE status='open'"))).scalar():
            sys.exit("Hay una caja abierta; ciérrala antes de sembrar la demo.")
        sim = Sim(db, random.Random(seed_value), start, days, staff)
        sim.existing_snapshots = {r[0] for r in (await db.execute(text("SELECT DISTINCT day FROM stock_value_daily"))).all()}
        await sim.plan_products()
        print(f"plan: {len(sim.pending_intro)} products, {len(sim.trade_pool)} cards for trade-ins; {start} → {real_today - timedelta(days=1)}")
        committed = 0
        try:
            for i in range(days):
                await sim.day(i)
                committed = len(Recorder.rows)      # only committed days go in the manifest
                if i == days - 20:
                    await sim.stock_alerts()
                if sim.local_day(i).day == 1 or i == days - 1:
                    print(f"  {sim.local_day(i)}  " + ", ".join(f"{k} {v}" for k, v in sorted(sim.counts.items())), flush=True)
        finally:
            manifest = {"created_at": REAL_DATETIME.utcnow().isoformat() + "Z", "snapshot": str(snap), "start": start.isoformat(),
                        "days": days, "email_domain": EMAIL_DOMAIN, "password": PASSWORD, "counts": dict(sim.counts),
                        "stock_value_days": sim.stock_value_days, "rows": Recorder.rows[:committed]}
            MANIFEST.write_text(json.dumps(manifest, ensure_ascii=False), encoding="utf-8")
            print(f"manifest: {MANIFEST} ({committed} rows)")
    _ = today


def status() -> None:
    if not MANIFEST.exists():
        print("No hay datos de demo.")
        return
    m = json.loads(MANIFEST.read_text(encoding="utf-8"))
    per = defaultdict(int)
    for t, _ in m["rows"]:
        per[t] += 1
    print(f"Sembrado {m['created_at']} · {m['start']} + {m['days']} días · snapshot {m['snapshot']}")
    print(", ".join(f"{k} {v}" for k, v in sorted(m["counts"].items())))
    print("filas:", ", ".join(f"{t} {n}" for t, n in sorted(per.items(), key=lambda x: -x[1])))


async def purge(yes: bool) -> None:
    if not MANIFEST.exists():
        sys.exit("No hay datos de demo que borrar.")
    m = json.loads(MANIFEST.read_text(encoding="utf-8"))
    from sqlalchemy import text
    from app.database import async_session
    import app.main  # noqa: F401  (every model registered)
    from app.database import Base
    tables = Base.metadata.tables
    if not yes:
        print(f"Borraría {len(m['rows'])} filas y {len(m['stock_value_days'])} días de valor de inventario. Agrega --yes.")
        return
    async with async_session() as db:
        done = 0
        for t, pk in reversed(m["rows"]):
            tbl = tables.get(t)
            if tbl is None:
                continue
            cols = list(tbl.primary_key.columns)
            cond = " AND ".join(f'"{c.name}" = :p{i}' for i, c in enumerate(cols))
            await db.execute(text(f'DELETE FROM "{t}" WHERE {cond}'), {f"p{i}": v for i, v in enumerate(pk)})
            done += 1
        for d in m["stock_value_days"]:
            await db.execute(text("DELETE FROM stock_value_daily WHERE day = :d"), {"d": d})
        # SKU code counters go back to the highest code still in use (demo SKUs took numbers)
        used: dict[str, int] = {}
        for (code,) in (await db.execute(text("SELECT code FROM sku"))).all():
            prefix, _, num = (code or "").rpartition("-")
            if prefix and num.isdigit():
                used[prefix] = max(used.get(prefix, 0), int(num))
        for (prefix,) in (await db.execute(text("SELECT prefix FROM sku_code_counter"))).all():
            if prefix in used:
                await db.execute(text("UPDATE sku_code_counter SET last = :n WHERE prefix = :p"), {"n": used[prefix], "p": prefix})
            else:
                await db.execute(text("DELETE FROM sku_code_counter WHERE prefix = :p"), {"p": prefix})
        await db.commit()
    MANIFEST.rename(MANIFEST.with_suffix(f".purged-{REAL_DATETIME.utcnow():%Y%m%dT%H%M%S}.json"))
    print(f"Borradas {done} filas de la demo. El catálogo, los archivos de TCGCSV y el historial de precios no se tocaron.")


def restore_help() -> None:
    m = json.loads(MANIFEST.read_text(encoding="utf-8")) if MANIFEST.exists() else {}
    print("Para volver exactamente a como estaba antes de la demo (se pierde todo lo hecho después):\n"
          "  docker compose stop backend\n"
          f"  docker compose run --rm backend python -m scripts.restore_db {m.get('snapshot', 'data/demo/before-demo-*.db')} --yes\n"
          "  docker compose start backend")


def main(argv=None) -> None:
    ap = argparse.ArgumentParser(prog="python -m scripts.demo_data")
    sub = ap.add_subparsers(dest="cmd", required=True)
    s = sub.add_parser("seed")
    s.add_argument("--days", type=int, default=365)
    s.add_argument("--seed", type=int, default=7)
    sub.add_parser("status")
    p = sub.add_parser("purge")
    p.add_argument("--yes", action="store_true")
    sub.add_parser("restore")
    a = ap.parse_args(argv)
    if a.cmd == "seed":
        asyncio.run(seed(a.days, a.seed))
    elif a.cmd == "status":
        status()
    elif a.cmd == "purge":
        asyncio.run(purge(a.yes))
    else:
        restore_help()


if __name__ == "__main__":
    main()
