"""Run the annual-filing watcher and notification queue once.

Usage:
    python -m app.jobs.watch_filings --once
    python -m app.jobs.watch_filings --once --days 400
"""
from __future__ import annotations

import argparse
import asyncio
import json
from typing import Any, Dict, Optional

from app.config import settings
from app.database import AsyncSessionLocal, init_db
from app.services.filing_watcher_service import watch_all
from app.services.notification_service import process_notifications


async def run_once(days: Optional[int] = None) -> Dict[str, Any]:
    await init_db()
    lookback = days or settings.watcher_lookback_days
    async with AsyncSessionLocal() as session:
        new_events = await watch_all(session, lookback)
        summary = await process_notifications(session, lookback)

    return {
        "lookback_days": lookback,
        "mailer": settings.mailer,
        "new_filings": [
            {
                "ticker": event.ticker,
                "market": event.market,
                "form": event.form,
                "fiscal_period": event.fiscal_period,
                "url": event.url,
            }
            for event in new_events
        ],
        "notifications": summary,
    }


def main() -> None:
    parser = argparse.ArgumentParser(description="Run the COMLB annual-filing watcher once.")
    parser.add_argument("--once", action="store_true", help="Required flag: run a single pass.")
    parser.add_argument(
        "--days",
        type=int,
        default=None,
        help="Lookback window in days (defaults to WATCHER_LOOKBACK_DAYS).",
    )
    args = parser.parse_args()
    if not args.once:
        parser.error("Only --once is supported; the daily schedule lives in the API process.")
    result = asyncio.run(run_once(args.days))
    print(json.dumps(result, indent=2, default=str))


if __name__ == "__main__":
    main()
