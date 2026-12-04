#!/usr/bin/env python3
"""Refresh the durable HK/China financial cache from a host with working data sources.

Production Render instances are blocked by Yahoo (crumb 429) and get nothing from
AKShare/Sina, so this runs where those sources work and writes straight to the
production database; the API serves those rows without a restart.

    DATABASE_URL=postgresql://... python backend/scripts/repopulate_asian_cache.py
"""
import argparse
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.services.asian_stock_service import (  # noqa: E402
    POPULAR_COMPANIES,
    _get_asian_cache,
    _get_db_url,
    fetch_china_stock_akshare,
    fetch_hk_stock_akshare,
    is_asian_ticker,
)


def directory_tickers():
    return [c["ticker"] for c in POPULAR_COMPANIES if is_asian_ticker(c["ticker"])]


def cached_rows(ticker):
    data = _get_asian_cache(ticker) or {}
    return len(data.get("financial_table") or [])


def refresh(ticker, force):
    rows = cached_rows(ticker)
    if not force and rows:
        return f"fresh ({rows} metrics)"
    fetch = fetch_hk_stock_akshare if ticker.upper().endswith(".HK") else fetch_china_stock_akshare
    started = time.monotonic()
    data = fetch(ticker, 10)
    if not data or not (data.get("financial_table") or []):
        return "failed"
    return f"ok ({len(data['financial_table'])} metrics, {time.monotonic() - started:.1f}s)"


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--tickers", help="Comma-separated tickers; defaults to the directory")
    parser.add_argument("--force", action="store_true", help="Refetch even when the cache row is fresh")
    args = parser.parse_args()

    tickers = [t.strip().upper() for t in args.tickers.split(",")] if args.tickers else directory_tickers()
    print(f"database: {_get_db_url().split('@')[-1]}")
    print(f"refreshing {len(tickers)} listings")

    failures = []
    for ticker in tickers:
        result = refresh(ticker, args.force)
        if result == "failed":
            failures.append(ticker)
        print(f"{ticker:<12} {result}", flush=True)

    print(f"done: {len(tickers) - len(failures)} served, {len(failures)} failed")
    if failures:
        print("failed: " + ", ".join(failures))
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
