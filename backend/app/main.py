import asyncio
import logging

from contextlib import asynccontextmanager

from fastapi import Depends, FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.routers import browse, conditions, images, market, online_buylist, payments, seo, unmatched
from app.routers import auth, buylist, cards, catalog, games, jobs, customers, dashboard, events, imports, library, locations, status, orders, stock_counts, prices, reports, sales, scan, scan_batches, scan_intake, settings as settings_router, shop, public_catalog, shifts, skus, staff_users, system, taller, tournaments
from app.config import secret_key, settings
from app.security.deps import require_owner, require_staff
from app.database import async_session
from app.jobs.scheduler import scheduler_loop

logging.basicConfig(level=logging.INFO)


@asynccontextmanager
async def lifespan(app: FastAPI):
    # One process only (E0 design): the scheduler, rate limits and scan intake
    # state assume a single uvicorn worker.
    secret_key()  # refuse to start in production without TCG_SECRET_KEY (E0 R3.2)
    task = asyncio.create_task(scheduler_loop(async_session))
    from app.recognition.intake import watcher_loop
    watcher = asyncio.create_task(watcher_loop(async_session))   # E5: scanner folder → open batch
    yield
    task.cancel()
    watcher.cancel()


app = FastAPI(title="TCG Store API", version="0.1.0", lifespan=lifespan)

app.add_middleware(
    CORSMiddleware,
    allow_origins=[o.strip() for o in settings.cors_origins.split(",") if o.strip()],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Every route has an audience (E0 R4, D8). tests/test_route_classification.py
# fails if a route is added without one.
PUBLIC = [payments.public_router, auth.router, conditions.public_router, online_buylist.public_router, shop.router, browse.router, seo.router, orders.public_router, public_catalog.router, customers.public_router, events.public_router, taller.public_router, library.public_router, tournaments.public_router]
STAFF = [dashboard.router, market.router, online_buylist.router, cards.router, catalog.router, jobs.router,
         skus.router, prices.router, sales.router, orders.router, buylist.router, scan.router, scan_batches.router, scan_intake.router,
         system.router, images.router, tournaments.router, staff_users.router, shifts.router, stock_counts.router, imports.router, status.router, customers.router, customers.loyalty_router, events.router, taller.router, library.router, locations.router]
OWNER = [games.router, conditions.router, conditions.menu_router, unmatched.router, settings_router.router, reports.router, status.admin_router]

for r in PUBLIC:
    app.include_router(r)
for r in STAFF:
    app.include_router(r, dependencies=[Depends(require_staff)])
for r in OWNER:
    app.include_router(r, dependencies=[Depends(require_owner)])
# Checks the session cookie itself (browsers can't send headers on a WebSocket).
app.include_router(scan_intake.ws_router)


@app.get("/health")
async def health():
    """200 only when the database answers (E6 R7.2). `version` is the git
    commit baked into the image; deploy/update.sh checks it after an update."""
    import os
    from fastapi.responses import JSONResponse
    from sqlalchemy import text
    from app.database import engine
    version = os.environ.get("GIT_COMMIT", "dev")
    try:
        async with engine.connect() as conn:
            await conn.execute(text("SELECT 1"))
    except Exception as exc:  # noqa: BLE001
        return JSONResponse({"status": "error", "version": version, "error": type(exc).__name__}, status_code=503)
    return {"status": "ok", "version": version}
