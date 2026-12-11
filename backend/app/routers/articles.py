from fastapi import APIRouter, HTTPException

from app.services import content_library_service

router = APIRouter(prefix="/api/articles", tags=["articles"])


@router.get("")
def list_articles():
    return content_library_service.article_list_payload()


@router.get("/{slug}")
def get_article(slug: str):
    article = content_library_service.get_article(slug)
    if article is None:
        raise HTTPException(status_code=404, detail="Article not found.")
    return article
