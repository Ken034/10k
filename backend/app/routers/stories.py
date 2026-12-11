from fastapi import APIRouter, HTTPException

from app.services import failure_story_service

router = APIRouter(prefix="/api/stories", tags=["stories"])


@router.get("/today")
def today_story():
    """The same story for the whole UTC day, rotating once at midnight."""
    return failure_story_service.today_story()


@router.get("")
def list_stories():
    return failure_story_service.list_payload()


@router.get("/{slug}")
def get_story(slug: str):
    story = failure_story_service.get_story(slug)
    if story is None:
        raise HTTPException(status_code=404, detail="Story not found.")
    return story
