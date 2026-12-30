"""E5 R6.7 / R4.5: delete scanner files of batches finished more than 30 days ago (rows stay as history)."""
import shutil
from datetime import datetime, timedelta

from sqlalchemy import or_, select

from app.jobs.runner import ItemSpec, JobHandler, RunContext, register


class ScanCleanup(JobHandler):
    name = "scan_cleanup"
    schedule_kind = "daily_utc"
    schedule_value = "10:30"
    max_attempts = 2
    resumable = False

    async def plan(self, ctx: RunContext) -> list[ItemSpec]:
        return [ItemSpec("cleanup", {}, "Borrar escaneos de lotes de hace más de 30 días")]

    async def process(self, ctx: RunContext, item: ItemSpec) -> dict:
        from app.models.scan_batch import ScanBatch
        from app.recognition import intake
        cutoff = datetime.utcnow() - timedelta(days=30)
        n = 0
        async with ctx.session_factory() as db:
            rows = (await db.execute(select(ScanBatch.id).where(ScanBatch.status.in_(("committed", "cancelled", "rejected")),
                                                                or_(ScanBatch.closed_at < cutoff, ScanBatch.created_at < cutoff)))).scalars()
            for bid in rows:
                d = intake.batch_dir(bid)
                if d.exists():
                    shutil.rmtree(d, ignore_errors=True)
                    n += 1
        ctx.summary["batches_cleaned"] = n
        return {"batches": n}


register(ScanCleanup())
