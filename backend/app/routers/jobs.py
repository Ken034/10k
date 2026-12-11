"""Protected jobs called by Render Cron (or any external scheduler)."""
import secrets

from fastapi import APIRouter, Depends, HTTPException, Request
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import settings
from app.database import get_db
from app.services.pe_value_service import (
    digest_payload,
    ensure_digest,
    send_digest,
    week_key,
)

router = APIRouter(prefix="/api/jobs", tags=["jobs"])

CRON_HEADER = "X-Cron-Token"


def _require_cron_token(request: Request) -> None:
    expected = (settings.cron_token or "").strip()
    if not expected:
        raise HTTPException(status_code=503, detail="CRON_TOKEN is not configured on this service.")
    supplied = request.headers.get(CRON_HEADER, "")
    if not supplied or not secrets.compare_digest(supplied, expected):
        raise HTTPException(status_code=401, detail="Invalid cron token.")


@router.post("/weekly-screen")
async def weekly_screen_job(request: Request, session: AsyncSession = Depends(get_db)):
    """Create the week's digest once, then (only if configured) mail it."""
    _require_cron_token(request)
    row = await ensure_digest(session)
    if row is None:
        raise HTTPException(status_code=500, detail="Could not create the weekly digest.")
    delivery = await send_digest(session, row)
    payload = digest_payload(row)
    return {
        "ok": True,
        "week": row.week,
        "expected_week": week_key(),
        "item_count": row.item_count,
        "universe_size": payload.get("universe_size"),
        "digest_url": f"/api/screener/pe-value/weekly?week={row.week}",
        "email": delivery,
    }
