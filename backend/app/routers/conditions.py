"""E15 condition guide: public texts (with the buylist % per condition, never market prices) and owner photo upload."""
from fastapi import APIRouter, Depends, File, HTTPException, UploadFile
from sqlalchemy.ext.asyncio import AsyncSession

from app.catalog.conditions import CODES, CONDITIONS, MARKS, TABLE
from app.database import get_db
from app.security.deps import Actor, actor
from app.services.audit import log_action
from app.settings_registry import get_setting, set_setting

public_router = APIRouter(prefix="/api/v1/public/shop", tags=["shop"])
router = APIRouter(prefix="/api/v1/admin/conditions", tags=["settings"])      # owner (mounted in main)
PHOTO_MAX = 8 * 1024 * 1024


@public_router.get("/conditions")
async def guide(db: AsyncSession = Depends(get_db)):
    out = []
    for code in CODES:
        c = CONDITIONS[code]
        out.append({"code": code, "name": c["name"], "en": c["en"], "short": c["short"],
                    "text": await get_setting(db, f"condition_{code.lower()}_text"),
                    "photo": await get_setting(db, f"condition_{code.lower()}_photo") or None,
                    "allowed": c["allowed"], "not_allowed": c["not_allowed"],
                    "buy_pct": int(await get_setting(db, f"buylist_condition_{code.lower()}_pct"))})
    return {"conditions": out, "table": [{"wear": w, "marks": m} for w, m in TABLE],
            "special": [ln for ln in (await get_setting(db, "condition_special_text") or "").splitlines() if ln.strip()],
            "marks": MARKS, "credit_bonus_pct": int(await get_setting(db, "buylist_credit_bonus_pct"))}


def _code(code: str) -> str:
    code = code.upper()
    if code not in CODES:
        raise HTTPException(404, "condición desconocida")
    return code


@router.post("/{code}/photo")
async def upload_photo(code: str, image: UploadFile = File(...), db: AsyncSession = Depends(get_db),
                       who: Actor = Depends(actor)):
    from app.config import settings
    from app.uploads import image_kind, new_name
    code = _code(code)
    data = await image.read(PHOTO_MAX + 1)
    if len(data) > PHOTO_MAX:
        raise HTTPException(413, "la foto puede pesar hasta 8 MB")
    ext = image_kind(data[:16])
    if ext is None:
        raise HTTPException(415, "la foto debe ser JPG, PNG o WebP")
    folder = settings.data_dir / "product_images"
    folder.mkdir(parents=True, exist_ok=True)
    name = new_name(ext)
    (folder / name).write_bytes(data)
    url = f"/api/v1/public/shop/images/{name}"
    await set_setting(db, f"condition_{code.lower()}_photo", url, who.label)
    await log_action(db, "condition", 0, f"photo_{code}", {"new": url}, user=who.label, actor=who)
    await db.commit()
    return {"code": code, "photo": url}


@router.delete("/{code}/photo", status_code=204)
async def remove_photo(code: str, db: AsyncSession = Depends(get_db), who: Actor = Depends(actor)):
    code = _code(code)
    await set_setting(db, f"condition_{code.lower()}_photo", "", who.label)
    await log_action(db, "condition", 0, f"photo_{code}_removed", {}, user=who.label, actor=who)
    await db.commit()


# --- E16: TCG menu newest sets (owner) ----------------------------------------------------------------
from pydantic import BaseModel  # noqa: E402

menu_router = APIRouter(prefix="/api/v1/admin/menu-sets", tags=["settings"])     # owner (mounted in main)


@menu_router.get("")
async def menu_sets(db: AsyncSession = Depends(get_db)):
    import json
    from sqlalchemy import select
    from app.catalog import newest_sets
    from app.catalog.games import enabled_game_ids
    from app.models.game import CardSet
    current, ov = await newest_sets.compute(db), await newest_sets.overrides(db)
    out = []
    for g in await enabled_game_ids(db):
        recent = (await db.execute(select(CardSet).where(CardSet.game_id == g, CardSet.released_at.is_not(None))
                                   .order_by(CardSet.released_at.desc()).limit(40))).scalars().all()
        o = ov.get(g, {"pin": [], "hide": []})
        out.append({"game_id": g, "picks": current.get(g, []), "pin": o["pin"], "hide": o["hide"],
                    "recent": [{"set_id": s.id, "name": s.name, "code": s.code, "released_at": s.released_at} for s in recent]})
    cached = await get_setting(db, "menu_newest_sets")
    return {"games": out, "cached": bool(cached) and json.loads(cached) == current}


class MenuOverride(BaseModel):
    pin: list[str] = []
    hide: list[str] = []


@menu_router.put("/{game_id}")
async def set_menu_sets(game_id: str, body: MenuOverride, db: AsyncSession = Depends(get_db), who: Actor = Depends(actor)):
    import json
    from app.catalog import newest_sets
    ov = await newest_sets.overrides(db)
    ov[game_id] = {"pin": body.pin[:3], "hide": body.hide[:50]}
    await set_setting(db, "menu_set_overrides", json.dumps(ov), who.label)
    out = await newest_sets.refresh(db)
    await log_action(db, "menu_sets", 0, f"override_{game_id}", ov[game_id], user=who.label, actor=who)
    await db.commit()
    return {"game_id": game_id, "picks": out.get(game_id, [])}
