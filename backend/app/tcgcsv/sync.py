"""One TCGCSV sync run for one game (E4 R2).

This is the manual-run version used by `scripts.tcgcsv_sync`. E4 task 6 wraps
the same steps in an E0 resumable job with one job item per file.
"""
from __future__ import annotations

import hashlib
import logging
from dataclasses import dataclass, field
from datetime import datetime
from typing import Protocol

from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.models.catalog import TcgcsvFile
from app.models.game import Game
from app.tcgcsv.client import FetchError, TcgcsvClient
from app.tcgcsv.files import FileStore
from app.tcgcsv.parse import Group, InvalidFile, parse_groups, parse_last_updated, parse_products

logger = logging.getLogger(__name__)

GROUPS_FILE_ID = 0


class Applier(Protocol):
    async def apply_groups(self, db: AsyncSession, game: Game, groups: list[Group]) -> None: ...
    async def apply_products(self, db: AsyncSession, game: Game, group: Group, rows: list[dict], data_date: str) -> dict: ...
    async def mark_stale(self, db: AsyncSession, game: Game, group_ids: list[int]) -> None: ...
    async def finalize(self, db: AsyncSession, game: Game) -> dict: ...


@dataclass
class FileFailure:
    group_id: int
    group_name: str
    url: str
    status: str  # failed | rejected
    error: str
    http_status: int | None = None


@dataclass
class SyncResult:
    game_id: str
    status: str = "running"  # skipped | succeeded | partial | failed
    last_updated: str | None = None
    groups: int = 0
    files_ok: int = 0
    failures: list[FileFailure] = field(default_factory=list)
    archived: str | None = None
    stats: dict = field(default_factory=dict)
    requests: int = 0


async def _file_state(db: AsyncSession, game_id: str, group_id: int, url: str) -> TcgcsvFile:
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


async def sync_game(
    session_factory: async_sessionmaker,
    game_id: str,
    client: TcgcsvClient,
    store: FileStore,
    applier: Applier,
    *,
    window_seconds: float = 60.0,
    force: bool = False,
) -> SyncResult:
    result = SyncResult(game_id=game_id)
    async with session_factory() as db:
        game = await db.get(Game, game_id)
        if game is None or not game.tcgcsv_category_id:
            raise ValueError(f"game {game_id} has no TCGCSV category")
        category = game.tcgcsv_category_id

        last_updated = parse_last_updated(await client.last_updated())
        result.last_updated = last_updated
        data_date = last_updated[:10]
        groups_url = client.url(f"tcgplayer/{category}/Groups.csv")
        groups_state = await _file_state(db, game_id, GROUPS_FILE_ID, groups_url)
        if not force and groups_state.data_date == last_updated and groups_state.last_status == "ok":
            result.status = "skipped"
            result.requests = client.requests_made
            await db.rollback()
            return result

        archived = store.rotate(game_id, data_date)
        result.archived = str(archived) if archived else None

        try:
            groups_data = await client.groups(category)
            groups = parse_groups(groups_data)
        except (FetchError, InvalidFile) as exc:
            groups_state.last_status = "failed"
            groups_state.last_error = str(exc)
            await db.commit()
            result.status = "failed"
            result.failures.append(FileFailure(GROUPS_FILE_ID, "Groups.csv", groups_url, "failed", str(exc)))
            result.requests = client.requests_made
            return result
        store.write_current(game_id, "Groups.csv", groups_data)
        await applier.apply_groups(db, game, groups)
        await db.commit()
        result.groups = len(groups)
        client.interval = max(client.interval, window_seconds / max(1, len(groups)))

        failed_ids: list[int] = []
        for group in groups:
            url = client.url(f"tcgplayer/{category}/{group.group_id}/ProductsAndPrices.csv")
            state = await _file_state(db, game_id, group.group_id, url)
            try:
                data = await client.products(category, group.group_id)
                rows = parse_products(data, group.group_id, previous_rows=state.last_ok_rows)
            except FetchError as exc:
                failure = FileFailure(group.group_id, group.name, url, "failed", str(exc), exc.status)
            except InvalidFile as exc:
                failure = FileFailure(group.group_id, group.name, url, "rejected", str(exc), 200)
            else:
                stats = await applier.apply_products(db, game, group, rows, data_date)
                _record_ok(state, data, len(rows), data_date)
                await db.commit()  # one transaction per file
                store.write_current(game_id, f"{group.group_id}.csv", data)
                _merge(result.stats, stats)
                result.files_ok += 1
                continue
            await db.rollback()
            game = await db.get(Game, game_id)  # rollback expires loaded rows
            state = await _file_state(db, game_id, group.group_id, url)
            state.last_status = failure.status
            state.last_error = failure.error
            state.last_http_status = failure.http_status
            await db.commit()
            result.failures.append(failure)
            failed_ids.append(group.group_id)
            logger.warning("TCGCSV %s group %s %s: %s", game_id, group.group_id, failure.status, failure.error)

        if failed_ids:
            await applier.mark_stale(db, game, failed_ids)
        else:
            _merge(result.stats, await applier.finalize(db, game))
        # A rollback above expires loaded rows, so look the state up again by key.
        groups_state = await _file_state(db, game_id, GROUPS_FILE_ID, groups_url)
        _record_ok(groups_state, groups_data, len(groups), last_updated)
        groups_state.last_status = "ok" if not failed_ids else "partial"
        await db.commit()

    store.set_data_date(game_id, data_date)
    result.status = "succeeded" if not result.failures else "partial"
    result.requests = client.requests_made
    return result
