"""Daily TCGCSV sync as a resumable job, one item per group file (E4 R2, task 6).

plan:      last-updated.txt (skip the run if nothing new), rotate yesterday's
           files into the archive, Groups.csv per game, one item per group.
process:   download one ProductsAndPrices.csv, validate, apply in one
           transaction, keep it in current/.
finalize:  mark prices of failed groups stale, delist cards missing from a
           complete run, record the data date,
           summary with failed files for the dashboard alert.

Requests are paced evenly over a window (default 60 min) and never faster
than one every 100 ms. A 24-hour budget of 5,000 requests keeps us well under
TCGCSV's ban threshold of 10,000.
"""
from __future__ import annotations

import hashlib
import json
from datetime import datetime, timedelta
from pathlib import Path

from sqlalchemy import select

from app.catalog.tcgcsv_apply import TcgcsvApplier
from app.config import settings
from app.jobs.runner import ItemSpec, JobHandler, RunContext, SkipRun, register
from app.models.catalog import TcgcsvFile
from app.models.game import CardSet, Game
from app.models.job import JobItem, JobRun
from app.settings_registry import get_setting
from app.tcgcsv.client import FetchError, TcgcsvClient
from app.tcgcsv.files import FileStore
from app.tcgcsv.parse import Group, InvalidFile, parse_groups, parse_last_updated, parse_products

GROUPS_FILE_ID = 0
DAILY_REQUEST_BUDGET = 5000
STALE_AFTER_DAYS = 3


class BudgetExceeded(RuntimeError):
    pass


async def _file_state(db, game_id: str, group_id: int, url: str) -> TcgcsvFile:
    row = await db.get(TcgcsvFile, (game_id, group_id))
    if row is None:
        row = TcgcsvFile(game_id=game_id, group_id=group_id, url=url)
        db.add(row)
    return row


def _record_ok(row: TcgcsvFile, data: bytes, rows: int, data_date: str) -> None:
    row.last_status = "ok"
    row.last_ok_at = datetime.utcnow()
    row.last_ok_sha256 = hashlib.sha256(data).hexdigest()
    row.last_ok_rows = rows
    row.last_ok_bytes = len(data)
    row.last_error = None
    row.last_http_status = 200
    row.data_date = data_date


def _merge(total: dict, part: dict) -> None:
    for k, v in part.items():
        total[k] = total.get(k, 0) + v


async def requests_last_24h(db) -> int:
    since = datetime.utcnow() - timedelta(hours=24)
    rows = (await db.execute(select(JobRun.summary).where(
        JobRun.job_name == "tcgcsv_sync", JobRun.started_at >= since))).scalars().all()
    return sum(json.loads(s).get("requests", 0) for s in rows if s)


class TcgcsvSyncHandler(JobHandler):
    name = "tcgcsv_sync"
    schedule_kind = "daily_utc"
    schedule_value = "21:00"  # TCGCSV publishes about 20:00 UTC
    max_attempts = 5

    # --- helpers --------------------------------------------------------

    def _client(self, ctx: RunContext) -> TcgcsvClient:
        if "client" not in ctx.state:
            ctx.state["client"] = TcgcsvClient(interval=1.0)
            ctx.state["owns_client"] = True
        return ctx.state["client"]

    def _store(self, ctx: RunContext) -> FileStore:
        if "store" not in ctx.state:
            root = ctx.params.get("data_dir") or str(settings.data_dir)
            ctx.state["store"] = FileStore(Path(root) / "tcgcsv")
        return ctx.state["store"]

    def _applier(self, ctx: RunContext) -> TcgcsvApplier:
        return ctx.state.setdefault("applier", TcgcsvApplier())

    def _count(self, ctx: RunContext) -> None:
        ctx.summary["requests"] = self._client(ctx).requests_made + ctx.state.get("requests_before", 0)

    async def _games(self, ctx: RunContext) -> list[str]:
        if ctx.params.get("games"):
            return list(ctx.params["games"])
        # Enabled games with a TCGCSV category, Riftbound first (main game),
        # then the rest by name.
        async with ctx.session_factory() as db:
            enabled = [g for (g,) in (await db.execute(select(Game.id).where(
                Game.enabled.is_(True), Game.tcgcsv_category_id.is_not(None)).order_by(Game.id))).all()]
        return sorted(enabled, key=lambda g: (g != "riftbound", g))

    # --- plan -----------------------------------------------------------

    async def plan(self, ctx: RunContext) -> list[ItemSpec]:
        client, store, applier = self._client(ctx), self._store(ctx), self._applier(ctx)
        force = bool(ctx.params.get("force"))
        ctx.summary.update(games={}, failures=[], warnings=[], stats={}, requests=0)
        async with ctx.session_factory() as db:
            used = await requests_last_24h(db)
        if used >= DAILY_REQUEST_BUDGET:
            raise RuntimeError(f"request budget reached: {used} requests in the last 24 h")

        last_updated = parse_last_updated(await client.last_updated())
        self._count(ctx)
        ctx.summary["last_updated"] = last_updated
        data_date = last_updated[:10]
        age = datetime.utcnow().date() - datetime.fromisoformat(data_date).date()
        if age.days >= STALE_AFTER_DAYS:
            ctx.summary["warnings"].append(f"TCGCSV has not published new data since {data_date}")

        items: list[ItemSpec] = []
        for game_id in await self._games(ctx):
            async with ctx.session_factory() as db:
                game = await db.get(Game, game_id)
                category = game.tcgcsv_category_id
                groups_url = client.url(f"tcgplayer/{category}/Groups.csv")
                state = await _file_state(db, game_id, GROUPS_FILE_ID, groups_url)
                if not force and state.data_date == last_updated and state.last_status == "ok":
                    ctx.summary["games"][game_id] = "up to date"
                    await db.rollback()
                    continue
                archived = store.rotate(game_id, data_date)
                try:
                    groups_data = await client.groups(category)
                    groups = parse_groups(groups_data)
                except (FetchError, InvalidFile) as exc:
                    self._count(ctx)
                    state.last_status = "failed"
                    state.last_error = str(exc)
                    await db.commit()
                    ctx.summary["games"][game_id] = "Groups.csv failed"
                    ctx.summary["failures"].append({"game": game_id, "group_id": 0, "group": "Groups.csv",
                                                    "url": groups_url, "status": "failed", "error": str(exc),
                                                    "http_status": getattr(exc, "status", None)})
                    continue
                self._count(ctx)
                store.write_current(game_id, "Groups.csv", groups_data)
                await applier.apply_groups(db, game, groups)
                _record_ok(state, groups_data, len(groups), last_updated)
                state.last_status = "running"
                await db.commit()
            ctx.summary["games"][game_id] = {"groups": len(groups), "archived": str(archived) if archived else None}
            for g in groups:
                items.append(ItemSpec(
                    key=f"{game_id}:{g.group_id}", label=f"{game_id} · {g.name}",
                    payload={"game": game_id, "category": category, "group_id": g.group_id, "name": g.name,
                             "abbreviation": g.abbreviation, "is_supplemental": g.is_supplemental,
                             "published_on": g.published_on, "data_date": data_date,
                             "last_updated": last_updated}))

        if not items:
            if ctx.summary["failures"]:
                raise RuntimeError("; ".join(f["error"] for f in ctx.summary["failures"]))
            raise SkipRun(f"TCGCSV not updated since {last_updated}")
        window = float(ctx.params.get("window_seconds", await self._window(ctx)))
        client.interval = max(client.interval, window / len(items)) if window else client.interval
        ctx.state["planned_all"] = True
        return items

    async def _window(self, ctx: RunContext) -> float:
        async with ctx.session_factory() as db:
            return float(await get_setting(db, "tcgcsv_sync_window_minutes")) * 60

    # --- process ----------------------------------------------------------

    async def process(self, ctx: RunContext, item: ItemSpec) -> dict:
        p = item.payload
        client, store, applier = self._client(ctx), self._store(ctx), self._applier(ctx)
        if ctx.summary.get("requests", 0) and ctx.summary["requests"] >= DAILY_REQUEST_BUDGET:
            raise BudgetExceeded("daily request budget reached")
        group = Group(group_id=p["group_id"], name=p["name"], abbreviation=p["abbreviation"],
                      is_supplemental=p["is_supplemental"], published_on=p["published_on"], modified_on=None)
        url = client.url(f"tcgplayer/{p['category']}/{p['group_id']}/ProductsAndPrices.csv")
        async with ctx.session_factory() as db:
            game = await db.get(Game, p["game"])
            if group.group_id not in applier._set_by_group:  # resumed in a new process
                set_row = (await db.execute(select(CardSet).where(
                    CardSet.game_id == game.id, CardSet.tcgcsv_group_id == group.group_id))).scalar_one_or_none()
                if set_row:
                    applier._set_by_group[group.group_id] = set_row.id
            state = await _file_state(db, game.id, group.group_id, url)
            try:
                data = await client.products(p["category"], group.group_id)
                rows = parse_products(data, group.group_id, previous_rows=state.last_ok_rows)
            except (FetchError, InvalidFile) as exc:
                self._count(ctx)
                state.last_status = "rejected" if isinstance(exc, InvalidFile) else "failed"
                state.last_error = str(exc)
                state.last_http_status = 200 if isinstance(exc, InvalidFile) else exc.status
                await db.commit()
                raise
            self._count(ctx)
            stats = await applier.apply_products(db, game, group, rows, p["data_date"])
            _record_ok(state, data, len(rows), p["data_date"])
            await db.commit()  # one transaction per file
        store.write_current(p["game"], f"{group.group_id}.csv", data)
        _merge(ctx.summary.setdefault("stats", {}), stats)
        game_summary = ctx.summary.setdefault("games", {}).setdefault(p["game"], {})
        if isinstance(game_summary, dict):
            _merge(game_summary.setdefault("stats", {}), stats)
        return stats

    # --- finalize ---------------------------------------------------------

    async def finalize(self, ctx: RunContext, ok: list[str], failed: list[str]) -> None:
        client, store, applier = self._client(ctx), self._store(ctx), self._applier(ctx)
        ctx.summary.setdefault("failures", [])
        ctx.summary.setdefault("stats", {})
        async with ctx.session_factory() as db:
            items = (await db.execute(select(JobItem).where(JobItem.run_id == ctx.run_id))).scalars().all()
            by_game: dict[str, dict] = {}
            for it in items:
                p = json.loads(it.payload or "{}")
                g = by_game.setdefault(p["game"], {"ok": 0, "failed": [], "data_date": p["data_date"],
                                                   "last_updated": p["last_updated"], "category": p["category"]})
                if it.status == "ok":
                    g["ok"] += 1
                else:
                    g["failed"].append(p["group_id"])
                    state = await db.get(TcgcsvFile, (p["game"], p["group_id"]))
                    ctx.summary["failures"].append({
                        "game": p["game"], "group_id": p["group_id"], "group": p["name"],
                        "url": state.url if state else None,
                        "status": state.last_status if state else "failed",
                        "http_status": state.last_http_status if state else None,
                        "error": it.last_error})
            for game_id, g in by_game.items():
                game = await db.get(Game, game_id)
                if g["failed"]:
                    await applier.mark_stale(db, game, g["failed"])
                elif ctx.state.get("planned_all"):  # complete run in this process
                    _merge(ctx.summary["stats"], await applier.finalize(db, game))
                state = await db.get(TcgcsvFile, (game_id, GROUPS_FILE_ID))
                if state:
                    state.last_status = "partial" if g["failed"] else "ok"
                await db.commit()
                store.set_data_date(game_id, g["data_date"])
            from app.pricing import history                  # E17: change points and trends for today's prices
            for day in sorted({g["data_date"] for g in by_game.values() if g.get("data_date")}):
                _merge(ctx.summary["stats"], {f"history_{k}": v for k, v in (await history.update(db, "tcgcsv", day)).items()})
                await db.commit()
            from app.catalog.slugs import fill_all as fill   # readable URLs and costs for new cards
            ctx.summary["slugs_added"] = await fill(db)
            await db.commit()
        self._count(ctx)

    async def close(self, ctx: RunContext) -> None:
        if ctx.state.pop("owns_client", False):
            await ctx.state.pop("client").__aexit__(None, None, None)


register(TcgcsvSyncHandler())
