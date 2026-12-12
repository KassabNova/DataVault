"""Run one TCGCSV sync for one game through the job runner and return a
compact result. Used by scripts.tcgcsv_sync and the tests; the scheduler runs
the same job (`tcgcsv_sync`) daily at 21:00 UTC."""
from __future__ import annotations

import json
from dataclasses import dataclass, field

from sqlalchemy.ext.asyncio import async_sessionmaker

from app.jobs.runner import create_run, execute_run, sync_jobs
from app.tcgcsv.client import TcgcsvClient
from app.tcgcsv.files import FileStore


@dataclass
class FileFailure:
    group_id: int
    group_name: str
    url: str | None
    status: str  # failed | rejected
    error: str | None
    http_status: int | None = None


@dataclass
class SyncResult:
    run_id: int
    game_id: str
    status: str  # skipped | succeeded | partial | failed
    last_updated: str | None = None
    groups: int = 0
    files_ok: int = 0
    failures: list[FileFailure] = field(default_factory=list)
    archived: str | None = None
    stats: dict = field(default_factory=dict)
    requests: int = 0
    error: str | None = None


async def sync_game(
    session_factory: async_sessionmaker,
    game_id: str,
    client: TcgcsvClient,
    store: FileStore,
    applier=None,
    *,
    window_seconds: float = 60.0,
    force: bool = False,
    retry_base_seconds: float | None = None,
    max_attempts: int | None = None,
    trigger: str = "manual",
) -> SyncResult:
    params: dict = {"games": [game_id], "force": force, "window_seconds": window_seconds}
    if retry_base_seconds is not None:
        params["_retry_base_seconds"] = retry_base_seconds
    if max_attempts is not None:
        params["_max_attempts"] = max_attempts
    state = {"client": client, "store": store}
    if applier is not None:
        state["applier"] = applier
    async with session_factory() as db:
        await sync_jobs(db)
        run = await create_run(db, "tcgcsv_sync", trigger, params)
    run = await execute_run(session_factory, run.id, state=state)
    return result_from_run(run, game_id)


def result_from_run(run, game_id: str) -> SyncResult:
    summary = json.loads(run.summary or "{}")
    game = (summary.get("games") or {}).get(game_id)
    return SyncResult(
        run_id=run.id, game_id=game_id, status=run.status, error=run.error,
        last_updated=summary.get("last_updated"),
        groups=game.get("groups", 0) if isinstance(game, dict) else 0,
        archived=game.get("archived") if isinstance(game, dict) else None,
        files_ok=run.items_ok,
        failures=[FileFailure(f["group_id"], f["group"], f.get("url"), f.get("status") or "failed",
                              f.get("error"), f.get("http_status")) for f in summary.get("failures", [])],
        stats=summary.get("stats", {}),
        requests=summary.get("requests", 0),
    )
