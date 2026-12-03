import asyncio
from apscheduler.schedulers.asyncio import AsyncIOScheduler
from apscheduler.triggers.cron import CronTrigger
from sqlalchemy.ext.asyncio import AsyncSession

from app.database import AsyncSessionLocal
from app.services.company_service import fetch_and_cache_company
from app.config import settings


SP500_TICKERS = [
    "AAPL", "MSFT", "AMZN", "NVDA", "GOOGL", "META", "TSLA", "GOOG", "BRK.B", "UNH",
    "JNJ", "XOM", "JPM", "V", "PG", "HD", "MA", "CVX", "MRK", "ABBV",
    "PEP", "KO", "BAC", "AVGO", "TMO", "COST", "DIS", "PFE", "WMT", "ABT",
    "ACN", "ADBE", "AMD", "AMGN", "AMT", "AXP", "BA", "BMY", "C", "CAT",
    "CHTR", "CL", "CMCSA", "COF", "COP", "CRM", "CSCO", "CSX", "DHR", "DUK",
    "EMR", "F", "FDX", "GD", "GE", "GILD", "GM", "GS", "HON", "IBM",
    "INTC", "INTU", "ISRG", "KHC", "LIN", "LLY", "LMT", "LOW", "MDT", "MMM",
    "MO", "MS", "NEE", "NFLX", "NKE", "ORCL", "PM", "PYPL", "QCOM", "RTX",
    "SBUX", "SCHW", "SO", "SPG", "SYK", "T", "TMUS", "TXN", "UNP", "UPS",
    "VZ", "WBA", "WFC", "ZTS"
]


async def prefetch_popular_tickers():
    print("Starting prefetch of popular tickers...")
    async with AsyncSessionLocal() as session:
        for ticker in SP500_TICKERS:
            try:
                await fetch_and_cache_company(session, ticker)
                await asyncio.sleep(0.2)  # be polite to SEC
            except Exception as e:
                print(f"Prefetch failed for {ticker}: {e}")
    print("Prefetch complete.")


scheduler = AsyncIOScheduler()
_scheduler_started = False


async def watch_filings_job():
    from app.jobs.watch_filings import run_once

    try:
        result = await run_once()
        summary = result.get("notifications") or {}
        print(
            "Filing watcher complete: "
            f"{len(result.get('new_filings') or [])} new filing(s), "
            f"{summary.get('emails', 0)} email(s), "
            f"{summary.get('failed', 0)} failure(s)"
        )
    except Exception as e:
        print(f"Filing watcher failed: {e}")


def start_scheduler():
    global _scheduler_started
    if _scheduler_started:
        return
    scheduled = False
    if settings.prefetch_enabled:
        scheduler.add_job(
            prefetch_popular_tickers,
            CronTrigger(hour=4, minute=0),
            id="prefetch",
            replace_existing=True,
        )
        scheduled = True
    if settings.watcher_enabled:
        scheduler.add_job(
            watch_filings_job,
            CronTrigger(hour=settings.watcher_hour, minute=0),
            id="watch_filings",
            replace_existing=True,
        )
        scheduled = True
    if not scheduled:
        return
    scheduler.start()
    _scheduler_started = True
