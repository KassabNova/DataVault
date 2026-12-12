"""Barcode / code lookup for the POS (kept at /products/lookup for the current
POS page). Product management now lives in /api/v1/skus."""
from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.ext.asyncio import AsyncSession

from app.database import get_db
from app.services import skus as svc

router = APIRouter(prefix="/api/v1/products", tags=["products"])


@router.get("/lookup")
async def lookup(barcode: str | None = None, sku: str | None = None, db: AsyncSession = Depends(get_db)):
    code = barcode or sku
    if not code:
        raise HTTPException(422, "barcode or sku is required")
    found = await svc.lookup(db, code)
    if found is None:
        raise HTTPException(404, "no SKU with that barcode or code")
    return (await svc.describe(db, [found]))[0]
