from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, Field
from sqlalchemy import select, desc
from sqlalchemy.ext.asyncio import AsyncSession

from app.security.deps import require_owner
from app.database import get_db
from app.services import skus as sku_svc
from app.models.card import Card
from app.models.price import PriceRecord, PricingRule
from app.services.pricing import calculate_store_prices
from app.database import async_session
from app.jobs.runner import create_run, sync_jobs
from app.jobs.scheduler import launch
from app.models.job import Job, JobRun

router = APIRouter(prefix="/api/v1", tags=["pricing"])


PRICE_JOBS = ("tcgcsv_sync", "price_sync")


@router.get("/prices/sync-status")
async def sync_status(db: AsyncSession = Depends(get_db)):
    """Latest run of each price job (details at /api/v1/jobs)."""
    from app.routers.jobs import run_dict
    out = {}
    for name in PRICE_JOBS:
        job = await db.get(Job, name)
        run = await db.get(JobRun, job.last_run_id) if job and job.last_run_id else None
        out[name] = run_dict(run) if run else None
    return out


@router.post("/prices/sync", status_code=202, dependencies=[Depends(require_owner)])
async def trigger_sync(job: str = "tcgcsv_sync", db: AsyncSession = Depends(get_db)):
    """Start a price job now (default: the TCGCSV sync)."""
    if job not in PRICE_JOBS:
        raise HTTPException(404, f"unknown price job {job}")
    await sync_jobs(db)
    try:
        run = await create_run(db, job, "manual")
    except RuntimeError as exc:
        raise HTTPException(409, str(exc))
    launch(async_session, run.id)
    return {"status": "started", "run_id": run.id}


@router.get("/prices/lookup")
async def get_card_prices(card_id: str = Query(...), db: AsyncSession = Depends(get_db)):
    card = (await db.execute(select(Card).where(Card.id == card_id))).scalar_one_or_none()
    if not card:
        raise HTTPException(404, "Card not found")

    store_prices = await calculate_store_prices(db, card_id, card.game_id, card.rarity)

    # Also get raw price records
    records = (await db.execute(
        select(PriceRecord)
        .where(PriceRecord.card_id == card_id)
        .order_by(desc(PriceRecord.fetched_at))
        .limit(10)
    )).scalars().all()

    return {
        "card_id": card_id,
        "card_name": card.name_en,
        "store": store_prices,
        "in_store": (await sku_svc.in_store(db, card_ids=[card_id])).get(card_id, []),
        "records": [
            {"source": r.source, "currency": r.currency, "market": r.price_market,
             "low": r.price_low, "high": r.price_high, "fetched_at": r.fetched_at.isoformat() if r.fetched_at else None}
            for r in records
        ],
    }


@router.get("/prices/history")
async def get_price_history(card_id: str = Query(...), limit: int = 50, db: AsyncSession = Depends(get_db)):
    records = (await db.execute(
        select(PriceRecord)
        .where(PriceRecord.card_id == card_id)
        .order_by(desc(PriceRecord.fetched_at))
        .limit(limit)
    )).scalars().all()
    return [
        {"source": r.source, "currency": r.currency, "market": r.price_market,
         "low": r.price_low, "high": r.price_high, "fetched_at": r.fetched_at.isoformat() if r.fetched_at else None}
        for r in records
    ]


# --- Pricing Rules ---

class RuleCreate(BaseModel):
    game_id: str | None = None
    rarity: str | None = None
    card_id: str | None = None
    category_id: str | None = None   # e.g. sealed: a markup for sealed products only
    sell_multiplier_bp: int = Field(11000, ge=0, le=100000)  # 11000 = x1.10
    buy_multiplier_bp: int = Field(6000, ge=0, le=100000)
    priority: int = 0


@router.get("/pricing/rules")
async def list_rules(db: AsyncSession = Depends(get_db)):
    result = await db.execute(select(PricingRule).order_by(desc(PricingRule.priority)))
    rules = result.scalars().all()
    return [
        {"id": r.id, "game_id": r.game_id, "rarity": r.rarity, "card_id": r.card_id, "category_id": r.category_id,
         "sell_multiplier_bp": r.sell_multiplier_bp, "buy_multiplier_bp": r.buy_multiplier_bp, "priority": r.priority}
        for r in rules
    ]


@router.post("/pricing/rules", status_code=201, dependencies=[Depends(require_owner)])
async def create_rule(body: RuleCreate, db: AsyncSession = Depends(get_db)):
    rule = PricingRule(**body.model_dump())
    db.add(rule)
    await db.commit()
    await db.refresh(rule)
    return {"id": rule.id, **body.model_dump()}


class RuleUpdate(BaseModel):
    sell_multiplier_bp: int | None = Field(None, ge=0, le=100000)
    buy_multiplier_bp: int | None = Field(None, ge=0, le=100000)


@router.patch("/pricing/rules/{rule_id}", dependencies=[Depends(require_owner)])
async def update_rule(rule_id: int, body: RuleUpdate, db: AsyncSession = Depends(get_db)):
    rule = await db.get(PricingRule, rule_id)
    if not rule:
        raise HTTPException(404, "Rule not found")
    for k, v in body.model_dump(exclude_none=True).items():
        setattr(rule, k, v)
    await db.commit()
    return {"id": rule.id, "sell_multiplier_bp": rule.sell_multiplier_bp, "buy_multiplier_bp": rule.buy_multiplier_bp}


@router.delete("/pricing/rules/{rule_id}", status_code=204, dependencies=[Depends(require_owner)])
async def delete_rule(rule_id: int, db: AsyncSession = Depends(get_db)):
    rule = (await db.execute(select(PricingRule).where(PricingRule.id == rule_id))).scalar_one_or_none()
    if not rule:
        raise HTTPException(404, "Rule not found")
    await db.delete(rule)
    await db.commit()
