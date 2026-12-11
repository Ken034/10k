from contextlib import asynccontextmanager
from fastapi import FastAPI
from fastapi.staticfiles import StaticFiles
from fastapi.middleware.cors import CORSMiddleware

from app.config import settings
from app.database import init_db
from app.routers import articles, auth, company, feed, filings, founders, jobs, screen, screener, stories, unsubscribe, watchlist
from app.scheduler import start_scheduler
from app.services.sec_client import get_ticker_mapping
import os


@asynccontextmanager
async def lifespan(app: FastAPI):
    await init_db()
    # Pre-warm ticker cache so first search is fast
    try:
        mapping = await get_ticker_mapping()
        print(f"Pre-warmed ticker cache: {len(mapping)} tickers loaded")
    except Exception as e:
        print(f"Failed to pre-warm ticker cache: {e}")
    start_scheduler()
    yield


app = FastAPI(title="SEC Financial Analyst", lifespan=lifespan)

_origins = [origin.strip() for origin in settings.frontend_origins.split(",") if origin.strip()]
app.add_middleware(
    CORSMiddleware,
    allow_origins=_origins,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(company.router)
app.include_router(filings.router)
app.include_router(auth.router)
app.include_router(watchlist.router)
app.include_router(unsubscribe.router)
app.include_router(screen.router)
app.include_router(screener.router)
app.include_router(stories.router)
app.include_router(articles.router)
app.include_router(founders.router)
app.include_router(feed.router)
app.include_router(jobs.router)


@app.get("/api/health")
async def health_check():
    return {"status": "ok"}

# Serve React static files
static_dir = os.path.join(os.path.dirname(__file__), "..", "static")
if os.path.isdir(static_dir):
    app.mount("/", StaticFiles(directory=static_dir, html=True), name="static")
