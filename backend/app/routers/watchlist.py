"""Watchlist API for annual-report alerts."""
from __future__ import annotations

from typing import Optional

from fastapi import APIRouter, Depends
from pydantic import BaseModel, Field
from sqlalchemy.ext.asyncio import AsyncSession

from app.database import get_db
from app.models.db_models import User
from app.services.auth_service import get_current_user
from app.services.watchlist_service import (
    add_watchlist_item,
    list_watchlist,
    remove_watchlist_item,
)

router = APIRouter(prefix="/api/watchlist", tags=["watchlist"])


class WatchlistAddBody(BaseModel):
    company_name: Optional[str] = Field(default=None, max_length=500)


@router.get("")
async def get_watchlist(
    user: User = Depends(get_current_user), session: AsyncSession = Depends(get_db)
):
    items = await list_watchlist(session, user)
    return {"items": items, "count": len(items)}


@router.post("/{ticker}")
async def follow_ticker(
    ticker: str,
    body: Optional[WatchlistAddBody] = None,
    user: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_db),
):
    item = await add_watchlist_item(
        session, user, ticker, company_name=body.company_name if body else None
    )
    return item


@router.delete("/{ticker}")
async def unfollow_ticker(
    ticker: str,
    user: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_db),
):
    removed = await remove_watchlist_item(session, user, ticker)
    return {"removed": removed, "ticker": ticker.upper()}
