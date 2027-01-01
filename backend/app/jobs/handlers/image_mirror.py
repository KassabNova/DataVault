"""E7 jobs: plan (daily), fetch (every 10 min), variants (manual / after definition changes), weekly re-check,
monthly verify. Fetching does nothing until `image_mirror_enabled` is on (store server only)."""
from app.jobs.runner import ItemSpec, JobHandler, RunContext, SkipRun, register


class ImageMirrorPlan(JobHandler):
    name = "image_mirror_plan"
    schedule_kind = "daily_utc"
    schedule_value = "09:00"            # 03:00 Mexico City
    max_attempts = 2
    resumable = False

    async def plan(self, ctx: RunContext) -> list[ItemSpec]:
        return [ItemSpec("plan", {}, "Planear imágenes")]

    async def process(self, ctx: RunContext, item: ItemSpec) -> dict:
        from app.images import planner
        async with ctx.session_factory() as db:
            out = await planner.run(db)
            await db.commit()
        ctx.summary.update(out)
        return out


class ImageMirrorFetch(JobHandler):
    name = "image_mirror_fetch"
    schedule_kind = "interval"
    schedule_value = str(10 * 60)
    max_attempts = 1
    resumable = False

    async def plan(self, ctx: RunContext) -> list[ItemSpec]:
        from app.images import fetcher
        from datetime import datetime
        limit = ctx.params.get("limit")
        async with ctx.session_factory() as db:
            g = await fetcher.gate(db, datetime.utcnow(), ignore_enabled=bool(limit) and int(limit) <= 500)
        if not g.ok:
            raise SkipRun({"disabled": "Descargas apagadas (image_mirror_enabled)", "paused": "En pausa",
                           "outside_hours": "Fuera del horario de descarga", "disk_low": f"Poco espacio: {g.free_gb:.0f} GB libres"
                           if g.free_gb is not None else "Poco espacio"}.get(g.reason, g.reason))
        return [ItemSpec("fetch", {}, "Descargar imágenes")]

    async def process(self, ctx: RunContext, item: ItemSpec) -> dict:
        from app.images import fetcher, maintenance
        limit = ctx.params.get("limit")
        limit = int(limit) if limit else None
        st = await fetcher.run(ctx.session_factory, limit=limit, source=ctx.params.get("source"),
                               ignore_enabled=bool(limit) and limit <= 500)
        out = {k: v for k, v in st.__dict__.items()}
        if st.downloaded:
            async with ctx.session_factory() as db:
                out["manifest"] = await maintenance.write_manifest(db)
        ctx.summary.update(out)
        if st.stopped == "disk_low":
            raise RuntimeError("disk_low: poco espacio libre, descargas detenidas")
        return out


class ImageVariants(JobHandler):
    name = "image_variants"
    schedule_kind = "manual"
    max_attempts = 1
    resumable = False

    async def plan(self, ctx: RunContext) -> list[ItemSpec]:
        return [ItemSpec("variants", {}, "Generar tamaños")]

    async def process(self, ctx: RunContext, item: ItemSpec) -> dict:
        from app.images import maintenance, variants
        total = {"checked": 0, "made": 0, "converted": 0, "bytes_saved": 0}
        while True:                                  # D14: older Scryfall PNG originals become WebP 90 first
            async with ctx.session_factory() as db:
                r = await maintenance.archive_existing(db)
                await db.commit()
            total["converted"] += r["converted"]
            total["bytes_saved"] += r["bytes_saved"]
            if r["converted"] == 0:
                break
        while True:
            async with ctx.session_factory() as db:
                r = await variants.regenerate(db, force=bool(ctx.params.get("force")) and total["checked"] == 0)
                await db.commit()
            total["checked"] += r["checked"]
            total["made"] += r["made"]
            if r["made"] == 0 or ctx.params.get("force"):
                break
        ctx.summary.update(total)
        return total


class ImageMirrorRecheck(JobHandler):
    name = "image_mirror_recheck"
    schedule_kind = "daily_utc"         # runs daily, works on Mondays only
    schedule_value = "10:00"
    max_attempts = 1
    resumable = False

    async def plan(self, ctx: RunContext) -> list[ItemSpec]:
        from datetime import datetime
        if datetime.utcnow().weekday() != 0 and not ctx.params.get("now"):
            raise SkipRun("Se revisa los lunes")
        return [ItemSpec("recheck", {}, "Revisar imágenes guardadas")]

    async def process(self, ctx: RunContext, item: ItemSpec) -> dict:
        from app.images import fetcher, maintenance
        async with ctx.session_factory() as db:
            ids = await maintenance.recheck_ids(db)
        st = await fetcher.run(ctx.session_factory, ids=ids, conditional=True, budget_s=6 * 3600)
        out = {"slice": len(ids), **st.__dict__}
        ctx.summary.update(out)
        return out


class ImageMirrorVerify(JobHandler):
    name = "image_mirror_verify"
    schedule_kind = "manual"
    max_attempts = 1
    resumable = False

    async def plan(self, ctx: RunContext) -> list[ItemSpec]:
        return [ItemSpec("verify", {}, "Verificar originales")]

    async def process(self, ctx: RunContext, item: ItemSpec) -> dict:
        from app.images import maintenance
        out = {"checked": 0, "missing": [], "changed": []}
        after = 0
        while True:
            async with ctx.session_factory() as db:
                r = await maintenance.verify(db, after)
            out["checked"] += r["checked"]
            out["missing"] += r["missing"]
            out["changed"] += r["changed"]
            after = r["last_id"]
            if r["done"]:
                break
        async with ctx.session_factory() as db:
            out["manifest"] = await maintenance.write_manifest(db)
        out["missing_count"], out["changed_count"] = len(out["missing"]), len(out["changed"])
        out["missing"], out["changed"] = out["missing"][:100], out["changed"][:100]
        ctx.summary.update(out)
        if out["missing_count"] or out["changed_count"]:
            raise RuntimeError(f"{out['missing_count']} originales faltan y {out['changed_count']} cambiaron")
        return out


for _h in (ImageMirrorPlan(), ImageMirrorFetch(), ImageVariants(), ImageMirrorRecheck(), ImageMirrorVerify()):
    register(_h)
