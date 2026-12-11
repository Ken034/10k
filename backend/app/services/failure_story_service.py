"""Daily failure story: a curated, sourced rotation that changes once per day."""
from __future__ import annotations

import json
from datetime import date, datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional

CONTENT_PATH = Path(__file__).resolve().parents[2] / "content" / "failure-stories.json"

_cache: Dict[str, Any] = {"mtime": None, "stories": []}


def _load() -> List[Dict[str, Any]]:
    try:
        mtime = CONTENT_PATH.stat().st_mtime
    except OSError:
        return []
    if _cache["mtime"] != mtime:
        try:
            raw = json.loads(CONTENT_PATH.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return _cache["stories"]
        stories = []
        seen = set()
        for entry in raw if isinstance(raw, list) else []:
            slug = str(entry.get("slug") or "").strip()
            if not slug or slug in seen:
                continue
            seen.add(slug)
            stories.append(entry)
        _cache["stories"] = stories
        _cache["mtime"] = mtime
    return _cache["stories"]


def all_stories() -> List[Dict[str, Any]]:
    return _load()


def get_story(slug: str) -> Optional[Dict[str, Any]]:
    for story in _load():
        if story.get("slug") == slug:
            return story
    return None


def _as_date(day: Optional[date]) -> date:
    return day or datetime.now(timezone.utc).date()


def today_story(day: Optional[date] = None) -> Dict[str, Any]:
    stories = _load()
    current = _as_date(day)
    if not stories:
        return {"date": current.isoformat(), "story": None, "index": None, "total": 0}
    index = current.toordinal() % len(stories)
    return {
        "date": current.isoformat(),
        "story": stories[index],
        "index": index,
        "total": len(stories),
        "next_change_at": f"{current.isoformat()}T00:00:00+00:00",
    }


def list_payload() -> Dict[str, Any]:
    stories = _load()
    categories: Dict[str, int] = {}
    for story in stories:
        key = str(story.get("category") or "other")
        categories[key] = categories.get(key, 0) + 1
    return {
        "stories": [
            {
                "slug": story.get("slug"),
                "subject": story.get("subject"),
                "year": story.get("year"),
                "category": story.get("category"),
                "market": story.get("market"),
                "sector": story.get("sector"),
                "summary": story.get("summary"),
                "lesson": story.get("lesson"),
                "pdf": story.get("pdf"),
            }
            for story in stories
        ],
        "total": len(stories),
        "categories": categories,
    }
