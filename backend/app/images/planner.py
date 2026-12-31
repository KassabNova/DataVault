"""E7 R1, R2.1–R2.2, R5.1: decide which images should exist (`image_asset`), in what order. Downloads nothing.

Priority: 0 = in inventory, 1 = sets released in the last year, 2 = the rest; within a level, games in the order
of `image_mirror_game_order`. Assets of disabled games (and MTG's TCGplayer copies when `image_mirror_secondary`
is off) become `disabled`; turning them back on restores them. Idempotent."""
from __future__ import annotations

from datetime import date, datetime, timedelta

from sqlalchemy import text

from app.catalog.games import enabled_game_ids
from app.images.sources import card_assets, tcgplayer_url
from app.settings_registry import get_setting

INSERT = text("INSERT INTO image_asset (subject_type, subject_id, face, source, role, game_id, source_url, status, priority, "
              "game_rank, attempts) VALUES (:st, :sid, :face, :source, :role, :game, :url, :status, :priority, :rank, 0)")
UPDATE = text("UPDATE image_asset SET source_url = :url, status = :status, priority = :priority, game_rank = :rank, "
              "role = :role WHERE id = :id")


def game_ranks(order: str) -> dict[str, int]:
    return {g.strip(): i for i, g in enumerate((order or "").split(",")) if g.strip()}


async def run(db, today: date | None = None, batch: int = 2000) -> dict:
    today = today or datetime.utcnow().date()
    enabled = set(await enabled_game_ids(db))
    ranks = game_ranks(await get_setting(db, "image_mirror_game_order"))
    secondary = bool(await get_setting(db, "image_mirror_secondary"))
    stocked_cards = {r for (r,) in (await db.execute(text(
        "SELECT DISTINCT card_id FROM sku WHERE card_id IS NOT NULL AND quantity > 0"))).all()}
    stocked_products = {r for (r,) in (await db.execute(text(
        "SELECT DISTINCT catalog_product_id FROM sku WHERE catalog_product_id IS NOT NULL AND quantity > 0"))).all()}
    since = (today - timedelta(days=365)).isoformat()
    new_sets = {r for (r,) in (await db.execute(text(
        "SELECT id FROM card_set WHERE coalesce(released_at, published_on, '') >= :s"), {"s": since})).all()}
    existing = {(st, sid, face, src): (aid, status, prio, rank, url, role, cur) for aid, st, sid, face, src, status, prio, rank, url, role, cur
                in (await db.execute(text("SELECT id, subject_type, subject_id, face, source, status, priority, game_rank, "
                                          "source_url, role, current_version_id FROM image_asset"))).all()}
    wanted: dict[tuple, dict] = {}

    def want(st, sid, game, set_id, stocked, a):
        prio = 0 if stocked else 1 if set_id in new_sets else 2
        wanted[(st, sid, a["face"], a["source"])] = {"st": st, "sid": sid, "face": a["face"], "source": a["source"],
                                                     "role": a["role"], "game": game, "url": a["url"], "priority": prio,
                                                     "rank": ranks.get(game, 99)}

    rows = await db.execute(text("SELECT id, game_id, set_id, tcgplayer_id, external_ids, metadata FROM card "
                                 "WHERE delisted_at IS NULL"))
    for cid, game, set_id, tcg, ext, meta in rows.all():
        if game not in enabled:
            continue
        for a in card_assets(game, cid, tcg, ext, meta, secondary):
            want("card", cid, game, set_id, cid in stocked_cards, a)
    for pid, game, set_id, tcg in (await db.execute(text(
            "SELECT id, game_id, set_id, tcgplayer_id FROM catalog_product WHERE delisted_at IS NULL"))).all():
        if game in enabled and (u := tcgplayer_url(tcg)):
            want("product", pid, game, set_id, pid in stocked_products,
                 {"face": "front", "source": "tcgplayer", "role": "primary", "url": u})

    inserts, updates = [], []
    out = {"assets": 0, "added": 0, "updated": 0, "disabled": 0, "restored": 0}
    for key, w in wanted.items():
        cur = existing.get(key)
        if cur is None:
            inserts.append({**w, "status": "pending"})
            continue
        aid, status, prio, rank, url, role, version = cur
        new_status = status
        if status == "disabled":
            new_status = "ok" if version else "pending"
            out["restored"] += 1
        elif url != w["url"] and status in ("failed", "source_gone"):
            new_status = "pending"                            # the source moved: try the new URL
        if (new_status, prio, rank, url, role) != (status, w["priority"], w["rank"], w["url"], w["role"]):
            updates.append({"id": aid, "url": w["url"], "status": new_status, "priority": w["priority"],
                            "rank": w["rank"], "role": w["role"]})
    for key, (aid, status, prio, rank, url, role, version) in existing.items():
        if key not in wanted and status != "disabled":
            updates.append({"id": aid, "url": url, "status": "disabled", "priority": prio, "rank": rank, "role": role})
            out["disabled"] += 1
    for i in range(0, len(inserts), batch):
        await db.execute(INSERT, inserts[i:i + batch])
    for i in range(0, len(updates), batch):
        await db.execute(UPDATE, updates[i:i + batch])
    out.update(assets=len(wanted), added=len(inserts), updated=len(updates) - out["disabled"])
    return out
