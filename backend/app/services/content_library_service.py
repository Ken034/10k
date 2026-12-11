"""Curated long-form case studies and founder profiles, loaded from JSON."""
from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Dict, List, Optional

CONTENT_DIR = Path(__file__).resolve().parents[2] / "content"
_cache: Dict[str, Dict[str, Any]] = {"articles": {"mtime": None, "items": []}, "founders": {"mtime": None, "items": []}}


def _load(kind: str) -> List[Dict[str, Any]]:
    path = CONTENT_DIR / f"{kind}.json"
    try:
        mtime = path.stat().st_mtime
    except OSError:
        return []
    bucket = _cache[kind]
    if bucket["mtime"] == mtime:
        return bucket["items"]
    try:
        raw = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return bucket["items"]
    items = []
    seen = set()
    for entry in raw if isinstance(raw, list) else []:
        slug = str(entry.get("slug") or "").strip()
        if not slug or slug in seen:
            continue
        seen.add(slug)
        entry = dict(entry)
        entry["word_count"] = _word_count(entry)
        entry["reading_minutes"] = max(1, round(entry["word_count"] / 220))
        items.append(entry)
    bucket["items"] = items
    bucket["mtime"] = mtime
    return items


def _word_count(entry: Dict[str, Any]) -> int:
    words = 0
    for section in entry.get("sections") or []:
        for paragraph in section.get("paragraphs") or []:
            words += len(str(paragraph).split())
    return words


def all_articles() -> List[Dict[str, Any]]:
    return _load("articles")


def all_founders() -> List[Dict[str, Any]]:
    return _load("founders")


def get_article(slug: str) -> Optional[Dict[str, Any]]:
    for entry in _load("articles"):
        if entry.get("slug") == slug:
            return entry
    return None


def get_founder(slug: str) -> Optional[Dict[str, Any]]:
    for entry in _load("founders"):
        if entry.get("slug") == slug:
            return entry
    return None


def article_summary(entry: Dict[str, Any]) -> Dict[str, Any]:
    return {
        "slug": entry.get("slug"),
        "title": entry.get("title"),
        "subject": entry.get("subject"),
        "year": entry.get("year"),
        "category": entry.get("category"),
        "market": entry.get("market"),
        "sector": entry.get("sector"),
        "dek": entry.get("dek"),
        "reading_minutes": entry.get("reading_minutes"),
        "word_count": entry.get("word_count"),
        "related_story": entry.get("related_story"),
        "pdf": entry.get("pdf"),
    }


def founder_summary(entry: Dict[str, Any]) -> Dict[str, Any]:
    return {
        "slug": entry.get("slug"),
        "name": entry.get("name"),
        "company": entry.get("company"),
        "role": entry.get("role"),
        "years": entry.get("years"),
        "market": entry.get("market"),
        "sector": entry.get("sector"),
        "summary": entry.get("summary"),
        "reading_minutes": entry.get("reading_minutes"),
        "word_count": entry.get("word_count"),
    }


def article_list_payload() -> Dict[str, Any]:
    items = _load("articles")
    return {
        "articles": [article_summary(item) for item in items],
        "total": len(items),
    }


def founder_list_payload() -> Dict[str, Any]:
    items = _load("founders")
    return {
        "founders": [founder_summary(item) for item in items],
        "total": len(items),
    }
