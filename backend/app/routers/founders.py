from fastapi import APIRouter, HTTPException

from app.services import content_library_service

router = APIRouter(prefix="/api/founders", tags=["founders"])


@router.get("")
def list_founders():
    return content_library_service.founder_list_payload()


@router.get("/{slug}")
def get_founder(slug: str):
    founder = content_library_service.get_founder(slug)
    if founder is None:
        raise HTTPException(status_code=404, detail="Founder profile not found.")
    return founder
