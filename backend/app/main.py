import asyncio
import logging

from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.routers import auth, buylist, cards, catalog, games, jobs, dashboard, inventory, orders, prices, products, sales, scan, scan_intake, settings as settings_router, shop, skus, staff_users, system, tournaments
from app.config import secret_key
from app.database import async_session
from app.jobs.scheduler import scheduler_loop

logging.basicConfig(level=logging.INFO)


@asynccontextmanager
async def lifespan(app: FastAPI):
    # One process only (E0 design): the scheduler, rate limits and scan intake
    # state assume a single uvicorn worker.
    secret_key()  # refuse to start in production without TCG_SECRET_KEY (E0 R3.2)
    task = asyncio.create_task(scheduler_loop(async_session))
    yield
    task.cancel()


app = FastAPI(title="TCG Store API", version="0.1.0", lifespan=lifespan)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:5173"],
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(games.router)
app.include_router(system.router)
app.include_router(dashboard.router)
app.include_router(auth.router)
app.include_router(staff_users.router)
app.include_router(inventory.router)
app.include_router(cards.router)
app.include_router(catalog.router)
app.include_router(jobs.router)
app.include_router(products.router)
app.include_router(skus.router)
app.include_router(prices.router)
app.include_router(sales.router)
app.include_router(orders.router)
app.include_router(buylist.router)
app.include_router(scan.router)
app.include_router(scan_intake.router)
app.include_router(shop.router)
app.include_router(tournaments.router)
app.include_router(settings_router.router)


@app.get("/health")
async def health():
    return {"status": "ok"}
