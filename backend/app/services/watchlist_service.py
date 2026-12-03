"""User watchlists for annual-filing alerts."""
from __future__ import annotations

import asyncio
from typing import Any, Dict, List, Optional

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.db_models import User, WatchlistItem
from app.services.asian_stock_service import (
    fetch_asian_stock,
    is_china_ticker,
    is_hk_ticker,
    normalize_ticker,
)
from app.services.sec_client import resolve_ticker


def market_for_ticker(ticker: str) -> str:
    if is_hk_ticker(ticker):
        return "HK"
    if is_china_ticker(ticker):
        return "CN"
    return "US"


def normalize_watch_ticker(ticker: str) -> str:
    value = (ticker or "").strip().upper()
    if is_hk_ticker(value) or is_china_ticker(value):
        return normalize_ticker(value)
    return value


async def _resolve_name(ticker: str, market: str) -> Optional[str]:
    try:
        if market == "US":
            info = await resolve_ticker(ticker)
            return info.get("name") if info else None
        loop = asyncio.get_event_loop()
        data = await loop.run_in_executor(None, fetch_asian_stock, ticker, 5)
        if data:
            return (data.get("profile") or {}).get("name")
    except Exception:
        return None
    return None


async def list_watchlist(session: AsyncSession, user: User) -> List[Dict[str, Any]]:
    rows = (
        await session.execute(
            select(WatchlistItem)
            .where(WatchlistItem.user_id == user.id)
            .order_by(WatchlistItem.created_at)
        )
    ).scalars().all()
    return [
        {
            "ticker": row.ticker,
            "market": row.market,
            "company_name": row.company_name,
            "created_at": row.created_at.isoformat() if row.created_at else None,
        }
        for row in rows
    ]


async def add_watchlist_item(
    session: AsyncSession, user: User, ticker: str, company_name: Optional[str] = None
) -> Dict[str, Any]:
    normalized = normalize_watch_ticker(ticker)
    market = market_for_ticker(normalized)

    existing = await session.scalar(
        select(WatchlistItem).where(
            WatchlistItem.user_id == user.id, WatchlistItem.ticker == normalized
        )
    )
    if existing is not None:
        return {
            "ticker": existing.ticker,
            "market": existing.market,
            "company_name": existing.company_name,
            "created": False,
        }

    name = (company_name or "").strip() or await _resolve_name(normalized, market)
    item = WatchlistItem(
        user_id=user.id,
        ticker=normalized,
        market=market,
        company_name=name or normalized,
    )
    session.add(item)
    try:
        await session.commit()
    except IntegrityError:
        await session.rollback()
        existing = await session.scalar(
            select(WatchlistItem).where(
                WatchlistItem.user_id == user.id, WatchlistItem.ticker == normalized
            )
        )
        if existing is not None:
            return {
                "ticker": existing.ticker,
                "market": existing.market,
                "company_name": existing.company_name,
                "created": False,
            }
        raise

    return {"ticker": normalized, "market": market, "company_name": item.company_name, "created": True}


async def remove_watchlist_item(session: AsyncSession, user: User, ticker: str) -> bool:
    normalized = normalize_watch_ticker(ticker)
    item = await session.scalar(
        select(WatchlistItem).where(
            WatchlistItem.user_id == user.id, WatchlistItem.ticker == normalized
        )
    )
    if item is None:
        return False
    await session.delete(item)
    await session.commit()
    return True


async def remove_watchlist_by_id(session: AsyncSession, user_id: int, ticker: str) -> bool:
    item = await session.scalar(
        select(WatchlistItem).where(
            WatchlistItem.user_id == user_id, WatchlistItem.ticker == ticker.upper()
        )
    )
    if item is None:
        return False
    await session.delete(item)
    await session.commit()
    return True
