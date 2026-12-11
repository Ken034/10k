import re

from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import HTMLResponse
from sqlalchemy.ext.asyncio import AsyncSession

from app.database import get_db
from app.services.pe_value_service import (
    compute_screen,
    digest_payload,
    ensure_digest,
    week_key,
)

router = APIRouter(prefix="/api/screener", tags=["screener"])

_WEEK_RE = re.compile(r"^\d{4}-W\d{2}$")


@router.get("/pe-value")
async def pe_value_screen(session: AsyncSession = Depends(get_db)):
    """Trailing P/E between 0 and 3, positive net income and low leverage."""
    return await compute_screen(session)


@router.get("/pe-value/weekly")
async def pe_value_weekly(
    week: str | None = None,
    format: str = "json",
    session: AsyncSession = Depends(get_db),
):
    if week is not None and not _WEEK_RE.match(week):
        raise HTTPException(status_code=400, detail="week must look like 2026-W50.")
    row = await ensure_digest(session, week)
    if row is None:
        raise HTTPException(status_code=404, detail="No digest stored for that week.")
    if format.lower() == "html":
        return HTMLResponse(content=row.html)
    payload = digest_payload(row)
    payload["html_url"] = f"/api/screener/pe-value/weekly?week={row.week}&format=html"
    payload["week"] = row.week
    payload["item_count"] = row.item_count
    payload["generated_at"] = row.created_at.isoformat() if row.created_at else payload.get("generated_at")
    return payload


@router.get("/pe-value/weeks")
async def pe_value_weeks(session: AsyncSession = Depends(get_db)):
    """The current ISO week, so callers can label the digest without guessing."""
    key = week_key()
    row = await ensure_digest(session, key)
    return {
        "week": key,
        "stored": row is not None,
        "item_count": row.item_count if row else 0,
        "html_url": f"/api/screener/pe-value/weekly?week={key}&format=html",
    }
