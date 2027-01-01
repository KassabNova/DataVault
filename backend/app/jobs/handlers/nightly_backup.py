"""Nightly backup job (E6 R5, task 7). Daily at 10:00 UTC = 04:00 in Mexico City.

plan:      check the backup disk (mounted, marker, not the data disk); a
           failure here fails the run, which shows as a dashboard alert.
items:     database, tcgcsv_archive, images, rclone (only with TCG_RCLONE_REMOTE).
finalize:  write LAST_BACKUP.json with every item's result.
"""
from __future__ import annotations

import asyncio
from datetime import datetime

from sqlalchemy import select

from app import backup
from app.config import settings
from app.images import paths
from app.jobs.runner import ItemSpec, JobHandler, RunContext, register
from app.models.job import JobItem
from app.settings_registry import get_setting
from app.store_time import today


class NightlyBackup(JobHandler):
    name = "nightly_backup"
    schedule_kind = "daily_utc"
    schedule_value = "10:00"
    max_attempts = 2
    retry_base_seconds = 60.0
    resumable = False

    async def plan(self, ctx: RunContext) -> list[ItemSpec]:
        target = backup.check_target(settings.backup_dir, settings.data_dir, settings.backup_allow_same_device)
        async with ctx.session_factory() as db:
            keep = {k: int(await get_setting(db, f"backup_keep_{k}")) for k in ("daily", "weekly", "monthly")}
        day = today()
        ctx.state.update(target=target, day=day, started=datetime.utcnow())
        items = [ItemSpec("database", {"day": day.isoformat(), **keep}, "Base de datos"),
                 ItemSpec("tcgcsv_archive", {}, "Archivo TCGCSV"),
                 ItemSpec("scryfall_prices", {}, "Archivo de precios Scryfall"),
                 ItemSpec("images", {}, "Imágenes originales"),
                 ItemSpec("taller", {}, "Fotos de solicitudes del Taller"),
                 ItemSpec("product_images", {}, "Fotos de productos")]
        if day.weekday() == 6 or ctx.params.get("history"):      # D16: the price history only on Sundays
            items.append(ItemSpec("history", {}, "Historial de precios (semanal)"))
        if settings.rclone_remote:
            items.append(ItemSpec("rclone", {}, f"Copia externa ({settings.rclone_remote})"))
        return items

    async def process(self, ctx: RunContext, item: ItemSpec) -> dict | None:
        target = ctx.state.get("target") or backup.check_target(
            settings.backup_dir, settings.data_dir, settings.backup_allow_same_device)
        day = ctx.state.get("day") or today()
        manifest = target / f"manifest-{day:%Y%m%d}.tsv"
        if item.key == "database":
            p = item.payload
            result = await asyncio.to_thread(backup.backup_database, backup.db_file(), target, day)
            result["pruned"] = await asyncio.to_thread(backup.prune_databases, target, p["daily"], p["weekly"], p["monthly"])
            return result
        if item.key == "tcgcsv_archive":
            return await asyncio.to_thread(backup.mirror_append_only, settings.data_dir / "tcgcsv" / "archive",
                                           target / "tcgcsv" / "archive", manifest)
        if item.key == "history":
            from pathlib import Path
            from app.pricing.history import history_path
            return await asyncio.to_thread(backup.backup_history, Path(history_path(str(backup.db_file()))), target, day)
        if item.key == "scryfall_prices":
            return await asyncio.to_thread(backup.mirror_append_only, settings.data_dir / "scryfall" / "archive",
                                           target / "scryfall" / "archive", manifest)
        if item.key == "images":
            return await asyncio.to_thread(backup.mirror_append_only, paths.root() / "originals",
                                           target / "images" / "originals", manifest)
        if item.key == "taller":
            return await asyncio.to_thread(backup.mirror_append_only, settings.data_dir / "taller", target / "taller", manifest)
        if item.key == "product_images":
            return await asyncio.to_thread(backup.mirror_append_only, settings.data_dir / "product_images",
                                           target / "product_images", manifest)
        if item.key == "rclone":
            return await asyncio.to_thread(backup.rclone_copy, target, settings.rclone_remote)
        raise ValueError(f"unknown item {item.key}")

    async def finalize(self, ctx: RunContext, ok: list[str], failed: list[str]) -> None:
        import json
        async with ctx.session_factory() as db:
            rows = (await db.execute(select(JobItem).where(JobItem.run_id == ctx.run_id).order_by(JobItem.seq))).scalars().all()
        items = {r.key: {"status": r.status, "result": json.loads(r.result) if r.result else None, "error": r.last_error}
                 for r in rows}
        record = {"status": "ok" if not failed else ("failed" if "database" in failed else "partial"),
                  "run_id": ctx.run_id, "day": str(ctx.state.get("day")), "started_at": ctx.state.get("started"),
                  "finished_at": datetime.utcnow(), "items": items}
        ctx.summary.update({"day": record["day"], "database": items.get("database", {}).get("result")})
        if failed:
            ctx.summary["warnings"] = [f"Respaldo incompleto: {', '.join(failed)}"]
        target = ctx.state.get("target")
        if target:
            await asyncio.to_thread(backup.write_last, target, record)


register(NightlyBackup())
