from fastapi import APIRouter, Depends, HTTPException, Request, Response
from pydantic import BaseModel, Field
from sqlalchemy.ext.asyncio import AsyncSession

from app.database import get_db
from app.services import feed_service

router = APIRouter(prefix="/api/feed", tags=["feed"])


class InterestBody(BaseModel):
    interests: list[str] = Field(default_factory=list, max_length=5)


class EventBody(BaseModel):
    content_id: str = Field(..., min_length=1, max_length=120)
    event_type: str = Field(..., max_length=20)
    tags: list[str] = Field(default_factory=list, max_length=12)


def _profile_bits(profile_key: str, user) -> dict:
    return {"signed_in": user is not None, "profile": profile_key.split(":", 1)[0]}


@router.get("")
async def feed(
    request: Request,
    response: Response,
    cursor: str | None = None,
    limit: int = 12,
    session: AsyncSession = Depends(get_db),
):
    profile_key, interests, user = await feed_service.resolve_profile(request, response, session)
    payload = await feed_service.get_feed(session, profile_key, interests, cursor=cursor, limit=limit)
    payload["profile"] = _profile_bits(profile_key, user)
    return payload


@router.get("/interests")
async def interests(
    request: Request,
    response: Response,
    session: AsyncSession = Depends(get_db),
):
    profile_key, selected, user = await feed_service.resolve_profile(request, response, session)
    return {
        "options": feed_service.INTEREST_CHIPS,
        "selected": selected,
        **({"profile": _profile_bits(profile_key, user)}),
    }


@router.put("/interests")
async def save_interests(
    body: InterestBody,
    request: Request,
    response: Response,
    session: AsyncSession = Depends(get_db),
):
    profile_key, _, user = await feed_service.resolve_profile(request, response, session)
    saved = await feed_service.save_interests(session, profile_key, body.interests)
    return {
        "options": feed_service.INTEREST_CHIPS,
        "selected": saved,
        "profile": _profile_bits(profile_key, user),
    }


@router.post("/events")
async def log_event(
    body: EventBody,
    request: Request,
    response: Response,
    session: AsyncSession = Depends(get_db),
):
    if body.event_type not in feed_service.EVENT_TYPES:
        raise HTTPException(status_code=400, detail="event_type must be impression, view, click or save.")
    profile_key, _, _ = await feed_service.resolve_profile(request, response, session)
    tags = await feed_service.tags_for_content(session, body.content_id) or body.tags
    await feed_service.record_event(session, profile_key, body.content_id, body.event_type, tags)
    return {"ok": True, "content_id": body.content_id, "event_type": body.event_type}
