#!/usr/bin/env python3
"""Pre-warm the shared production cache for popular US tickers.

Production Render instances are blocked by Yahoo (crumb 429), so quote-dependent
work happens here; the durable part this script warms is the SEC statement cache
in the shared Neon database. With those rows present, production report requests
are served from cache instead of cold-fetching from SEC.

    DATABASE_URL=postgresql://... python backend/scripts/prewarm_reports.py
"""
import argparse
import asyncio
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.database import AsyncSessionLocal  # noqa: E402
from app.services.company_service import fetch_and_cache_company  # noqa: E402

POPULAR_US = ["AAPL", "MSFT", "GOOGL", "AMZN", "NVDA", "TSLA", "JPM", "VZ"]


async def warm(ticker: str) -> str:
    started = time.monotonic()
    try:
        async with AsyncSessionLocal() as session:
            company = await fetch_and_cache_company(session, ticker)
    except Exception as exc:  # noqa: BLE001 - network/library errors are expected
        return f"failed ({type(exc).__name__})"
    if company is None:
        return "failed"
    return f"ok ({time.monotonic() - started:.1f}s)"


async def run(tickers):
    failures = []
    for ticker in tickers:
        result = await warm(ticker)
        if result.startswith("failed"):
            failures.append(ticker)
        print(f"{ticker:<12} {result}", flush=True)
    print(f"done: {len(tickers) - len(failures)} warmed, {len(failures)} failed")
    if failures:
        print("failed: " + ", ".join(failures))
        return 1
    return 0


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--tickers", help="Comma-separated tickers; defaults to the popular US list")
    args = parser.parse_args()
    tickers = [t.strip().upper() for t in args.tickers.split(",")] if args.tickers else POPULAR_US
    print(f"pre-warming {len(tickers)} US listings")
    return asyncio.run(run(tickers))


if __name__ == "__main__":
    sys.exit(main())
