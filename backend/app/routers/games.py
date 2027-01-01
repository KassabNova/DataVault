"""Game support page (E4 R1): list games with sync status and counts, enable
(starts a full download) and disable (hides the game, keeps its data).
Owner-only protection comes with E0 task 7."""
import json
from datetime import datetime
from pathlib import Path

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.catalog import unmatched as unmatched_review
from app.config import settings
from app.database import async_session, get_db
from app.jobs import scheduler
from app.jobs.runner import create_run, is_running, sync_jobs
from app.models.card import Card
from app.models.catalog import CatalogProduct, CurrentPrice, TcgcsvFile
from app.models.game import CardSet, Game
from app.models.job import JobRun
from app.settings_registry import get_setting
from app.tcgcsv.files import FileStore

router = APIRouter(prefix="/api/v1/admin/games", tags=["games"])  # owner (mounted in main)


def _iso(dt: datetime | None) -> str | None:
    return dt.isoformat() if dt else None


async def _counts(db: AsyncSession, column, *where) -> dict[str, int]:
    return dict((await db.execute(select(column, func.count()).where(*where).group_by(column))).all())


async def _last_run_stats(db: AsyncSession) -> dict[str, dict]:
    """Per-game stats from the newest TCGCSV run that touched each game."""
    out: dict[str, dict] = {}
    runs = (await db.execute(select(JobRun).where(JobRun.job_name == "tcgcsv_sync", JobRun.summary.is_not(None))
                             .order_by(JobRun.id.desc()).limit(30))).scalars()
    for r in runs:
        for game_id, g in (json.loads(r.summary).get("games") or {}).items():
            if game_id not in out and isinstance(g, dict) and "stats" in g:
                out[game_id] = {"run_id": r.id, **g["stats"]}
    return out


@router.get("")
async def games_admin(db: AsyncSession = Depends(get_db)):
    games = (await db.execute(select(Game).order_by(Game.name))).scalars().all()
    sets = await _counts(db, CardSet.game_id)
    cards = await _counts(db, Card.game_id, Card.delisted_at.is_(None))
    sealed = await _counts(db, CatalogProduct.game_id, CatalogProduct.delisted_at.is_(None))
    unclassified = await _counts(db, CatalogProduct.game_id, CatalogProduct.delisted_at.is_(None),
                                 func.coalesce(CatalogProduct.product_type_override, CatalogProduct.product_type) == "unclassified")
    priced_cards = dict((await db.execute(
        select(Card.game_id, func.count(func.distinct(CurrentPrice.subject_id)))
        .join(Card, (CurrentPrice.subject_type == "card") & (CurrentPrice.subject_id == Card.id))
        .group_by(Card.game_id))).all())
    stale = dict((await db.execute(
        select(TcgcsvFile.game_id, func.count()).where(TcgcsvFile.last_status.in_(("failed", "rejected")))
        .group_by(TcgcsvFile.game_id))).all())
    stats = await _last_run_stats(db)
    sf = (await db.execute(select(JobRun).where(JobRun.job_name == "scryfall_sync", JobRun.status == "succeeded")
                           .order_by(JobRun.id.desc()).limit(1))).scalar_one_or_none()
    scryfall = json.loads(sf.summary) if sf and sf.summary else None
    store = FileStore(Path(settings.data_dir) / "tcgcsv")
    running = await is_running(db, "tcgcsv_sync")

    out = []
    for g in games:
        groups_file = await db.get(TcgcsvFile, (g.id, 0))
        failed = (await db.execute(select(TcgcsvFile).where(
            TcgcsvFile.game_id == g.id, TcgcsvFile.last_status.in_(("failed", "rejected"))))).scalars().all()
        s = stats.get(g.id, {})
        out.append({
            "id": g.id, "name": g.name, "enabled": g.enabled, "enabled_at": _iso(g.enabled_at),
            "catalog_source": g.catalog_source, "price_source": g.price_source,
            "tcgcsv_category_id": g.tcgcsv_category_id,
            "counts": {"sets": sets.get(g.id, 0), "cards": cards.get(g.id, 0), "sealed": sealed.get(g.id, 0),
                       "priced_cards": priced_cards.get(g.id, 0)},
            "last_sync": None if groups_file is None else {
                "status": groups_file.last_status, "at": _iso(groups_file.last_ok_at),
                "data_date": (groups_file.data_date or "")[:10] or None, "error": groups_file.last_error,
            },
            "failed_files": [{"group_id": f.group_id, "url": f.url, "status": f.last_status,
                              "http_status": f.last_http_status, "error": f.last_error} for f in failed],
            "stale_groups": stale.get(g.id, 0),
            "unclassified_sealed": unclassified.get(g.id, 0),
            **({"unmatched": await unmatched_review.counts(db, g.id)} if g.catalog_source != "tcgcsv" else {}),
            "archive_bytes": store.archive_bytes(g.id),
            "sync_running": running,
            **({"scryfall": {"at": _iso(sf.finished_at),
                             **{k: scryfall.get(k) for k in ("known", "with_tcgplayer_id", "coverage_pct", "prices", "missing_ids_by_layout")}}}
               if g.id == "mtg" and scryfall else {}),
        })
    return out


async def _start_full_download(db: AsyncSession, game: Game) -> dict:
    if not game.tcgcsv_category_id:
        return {"full_download": "not_available"}
    await sync_jobs(db)
    if await is_running(db, "tcgcsv_sync"):
        # The game is enabled now, so the next daily run includes it.
        return {"full_download": "queued_for_next_run"}
    window = float(await get_setting(db, "tcgcsv_sync_window_minutes")) * 60
    run = await create_run(db, "tcgcsv_sync", "manual",
                           {"games": [game.id], "force": True, "window_seconds": window, "reason": "game_enabled"})
    scheduler.launch(async_session, run.id)
    return {"full_download": "started", "run_id": run.id}


@router.post("/{game_id}/enable")
async def enable_game(game_id: str, db: AsyncSession = Depends(get_db)):
    game = await db.get(Game, game_id)
    if game is None:
        raise HTTPException(404, "game not found")
    game.enabled = True
    game.enabled_at = datetime.utcnow()
    await db.commit()
    return {"id": game.id, "enabled": True, **(await _start_full_download(db, game))}


@router.post("/{game_id}/disable")
async def disable_game(game_id: str, db: AsyncSession = Depends(get_db)):
    game = await db.get(Game, game_id)
    if game is None:
        raise HTTPException(404, "game not found")
    game.enabled = False
    await db.commit()
    return {"id": game.id, "enabled": False}
