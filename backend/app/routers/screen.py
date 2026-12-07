from fastapi import APIRouter

from app.services.value_screen_service import get_latest

router = APIRouter(prefix="/api/screen", tags=["screen"])


@router.get("/value")
def value_screen():
    """Latest weekly screen: trailing P/E <= 3 with almost no debt."""
    return get_latest()
