"""Heuristic "For you" feed: tag affinity with time decay plus exploration.

No model training. The ranking is a pure function so the preference learning is
covered by unit tests with synthetic events; the router only loads the catalog,
the user's events and their interest chips.
"""
from __future__ import annotations

import base64
import hashlib
import json
import math
import re
import secrets
from datetime import datetime, timedelta, timezone
from typing import Any, Dict, Iterable, List, Optional, Sequence, Tuple

from fastapi import Request, Response
from sqlalchemy import desc, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import settings
from app.models.db_models import Company, FeedEvent, FeedProfile, Filing, FilingEvent, User
from app.services import content_library_service, failure_story_service
from app.services.auth_service import user_from_session_token
from app.services.pe_value_service import compute_screen
from app.services.peer_universe import sector_label

EVENT_WEIGHTS = {"impression": 0.05, "view": 1.0, "click": 2.5, "save": 4.0}
EVENT_TYPES = set(EVENT_WEIGHTS)
AFFINITY_HALF_LIFE_DAYS = 14.0
SEEN_DAYS = 7
TYPE_PRIOR = {
    "story": 0.92,
    "article": 0.8,
    "founder": 0.72,
    "screen": 0.86,
    "filing": 0.62,
    "report": 0.45,
}
RECENCY_HALF_LIFE = {
    "filing": 5.0,
    "screen": 14.0,
    "story": 365.0,
    "article": 365.0,
    "founder": 120.0,
    "report": 60.0,
}
ANON_RE = re.compile(r"^[A-Za-z0-9_-]{16,64}$")

INTEREST_CHIPS: List[Dict[str, Any]] = [
    {
        "id": "fraud",
        "label": "Fraud stories",
        "description": "Accounting that hid the financing, and what broke it open.",
        "tags": ["category:fraud"],
    },
    {
        "id": "retail",
        "label": "Retail failures",
        "description": "Store networks, leases and the customers who stopped walking in.",
        "tags": ["category:retail"],
    },
    {
        "id": "founder",
        "label": "Founder downfalls",
        "description": "Founder-led companies that outran their evidence.",
        "tags": ["category:founder", "type:founder"],
    },
    {
        "id": "deep-value",
        "label": "Deep-value stocks",
        "description": "This week's low P/E, low-leverage screen picks.",
        "tags": ["type:screen"],
    },
    {
        "id": "filings",
        "label": "Filing alerts",
        "description": "New 10-K, 20-F and 10-Q filings from companies you can research here.",
        "tags": ["type:filing"],
    },
]
INTEREST_BY_ID = {chip["id"]: chip for chip in INTEREST_CHIPS}


# --------------------------------------------------------------------------- #
# time helpers (naive UTC everywhere, matching the rest of the app)
# --------------------------------------------------------------------------- #
def utcnow() -> datetime:
    return datetime.now(timezone.utc).replace(tzinfo=None)


def parse_ts(value: Any) -> Optional[datetime]:
    if isinstance(value, datetime):
        return value.replace(tzinfo=None) if value.tzinfo else value
    if not value:
        return None
    try:
        parsed = datetime.fromisoformat(str(value).replace("Z", "+00:00"))
    except ValueError:
        return None
    return parsed.replace(tzinfo=None) if parsed.tzinfo else parsed


def _iso(value: Optional[datetime]) -> Optional[str]:
    return value.isoformat() + "Z" if value else None


def _slug(value: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", (value or "").lower()).strip("-")


# --------------------------------------------------------------------------- #
# ranking
# --------------------------------------------------------------------------- #
def compute_affinity(
    events: Sequence[Dict[str, Any]],
    interests: Sequence[str],
    now: Optional[datetime] = None,
) -> Dict[str, float]:
    now = now or utcnow()
    affinity: Dict[str, float] = {}
    for event in events:
        weight = EVENT_WEIGHTS.get(str(event.get("event_type")), 0.0)
        created = parse_ts(event.get("created_at"))
        if not weight or created is None:
            continue
        age_days = max(0.0, (now - created).total_seconds() / 86400.0)
        decay = math.exp(-math.log(2) * age_days / AFFINITY_HALF_LIFE_DAYS)
        for tag in event.get("tags") or []:
            affinity[str(tag)] = affinity.get(str(tag), 0.0) + weight * decay
    for interest in interests:
        chip = INTEREST_BY_ID.get(str(interest))
        if not chip:
            continue
        for tag in chip["tags"]:
            affinity[tag] = affinity.get(tag, 0.0) + 3.0
    return affinity


def _item_score(item: Dict[str, Any], affinity: Dict[str, float], now: datetime, cold: bool) -> float:
    tags = item.get("tags") or []
    hits = sum(affinity.get(tag, 0.0) for tag in tags)
    affinity_score = hits / (1.0 + hits) if hits else 0.0
    published = parse_ts(item.get("published_at")) or now
    age_days = max(0.0, (now - published).total_seconds() / 86400.0)
    half_life = RECENCY_HALF_LIFE.get(str(item.get("type")), 30.0)
    recency = math.exp(-math.log(2) * age_days / half_life)
    prior = TYPE_PRIOR.get(str(item.get("type")), 0.4)
    if cold:
        score = 0.62 * prior + 0.38 * recency
        if (item.get("meta") or {}).get("is_today"):
            score += 0.18
        return score
    return 0.58 * affinity_score + 0.27 * recency + 0.15 * prior


def _tiebreak(item_id: str, seed: str) -> str:
    return hashlib.sha1(f"{seed}:{item_id}".encode("utf-8")).hexdigest()


def rank_items(
    items: Sequence[Dict[str, Any]],
    affinity: Dict[str, float],
    seen_ids: Iterable[str] = (),
    now: Optional[datetime] = None,
    limit: int = 12,
    offset: int = 0,
    exploration_ratio: float = 0.18,
    seed: str = "",
) -> Tuple[List[Dict[str, Any]], int]:
    """Return (page, total_available) for a stable, deduped ranking."""
    now = now or utcnow()
    seen = set(seen_ids)
    pool = [item for item in items if item.get("id") not in seen]
    cold = not affinity
    ranked = sorted(
        pool,
        key=lambda item: (-_item_score(item, affinity, now, cold), _tiebreak(item.get("id", ""), seed)),
    )

    if cold:
        # Cold start: round-robin the top of each type so the first screen is a
        # mix of stories, screen picks, filings and reports, not a story wall.
        buckets: Dict[str, List[Dict[str, Any]]] = {}
        for item in ranked:
            buckets.setdefault(str(item.get("type") or "other"), []).append(item)
        preferred = ["story", "article", "founder", "screen", "filing", "report"]
        order = preferred + [key for key in buckets if key not in preferred]
        mixed: List[Dict[str, Any]] = []
        index = 0
        while len(mixed) < len(ranked):
            added = False
            for key in order:
                bucket = buckets.get(key) or []
                if index < len(bucket):
                    mixed.append(bucket[index])
                    added = True
            if not added:
                break
            index += 1
        ranked = mixed

    if not cold and exploration_ratio > 0:
        exploration = [
            item
            for item in ranked
            if sum(1 for tag in item.get("tags") or [] if tag not in affinity) >= 2
        ]
        step = max(2, int(round(1.0 / max(0.05, min(0.4, exploration_ratio)))))
        final: List[Dict[str, Any]] = []
        chosen = set()
        base_index = 0
        explore_index = 0
        target = len(ranked)
        while len(final) < target:
            want_explore = (len(final) + 1) % step == 0
            picked = None
            if want_explore:
                while explore_index < len(exploration):
                    candidate = exploration[explore_index]
                    explore_index += 1
                    if candidate.get("id") not in chosen:
                        picked = candidate
                        break
            if picked is None:
                while base_index < len(ranked):
                    candidate = ranked[base_index]
                    base_index += 1
                    if candidate.get("id") not in chosen:
                        picked = candidate
                        break
            if picked is None:
                break
            chosen.add(picked.get("id"))
            final.append(picked)
        ranked = final

    total = len(ranked)
    return ranked[offset : offset + limit], total


# --------------------------------------------------------------------------- #
# cursor
# --------------------------------------------------------------------------- #
def encode_cursor(offset: int, snapshot: datetime) -> str:
    raw = json.dumps({"o": offset, "t": snapshot.isoformat()}).encode("utf-8")
    return base64.urlsafe_b64encode(raw).decode("ascii").rstrip("=")


def decode_cursor(cursor: Optional[str]) -> Tuple[int, Optional[datetime]]:
    if not cursor:
        return 0, None
    try:
        padded = cursor + "=" * (-len(cursor) % 4)
        data = json.loads(base64.urlsafe_b64decode(padded).decode("utf-8"))
        offset = max(0, int(data.get("o") or 0))
        return offset, parse_ts(data.get("t"))
    except (ValueError, TypeError, json.JSONDecodeError):
        return 0, None


# --------------------------------------------------------------------------- #
# catalog
# --------------------------------------------------------------------------- #
async def build_catalog(session: AsyncSession) -> List[Dict[str, Any]]:
    now = utcnow()
    items: List[Dict[str, Any]] = []

    today = failure_story_service.today_story()
    today_slug = ((today.get("story") or {}).get("slug")) if today else None
    for story in failure_story_service.all_stories():
        category = str(story.get("category") or "other")
        tags = ["type:story", f"category:{_slug(category)}"]
        if story.get("market"):
            tags.append(f"market:{str(story['market']).upper()}")
        if story.get("sector"):
            tags.append(f"sector:{_slug(str(story['sector']))}")
        is_today = story.get("slug") == today_slug
        year = story.get("year") or 2000
        items.append(
            {
                "id": f"story:{story.get('slug')}",
                "type": "story",
                "title": str(story.get("subject") or "Business failure"),
                "summary": story.get("summary"),
                "href": f"/stories/{story.get('slug')}",
                "tags": tags,
                "published_at": _iso(now) if is_today else f"{int(year)}-12-31T00:00:00Z",
                "meta": {
                    "slug": story.get("slug"),
                    "year": story.get("year"),
                    "category": category,
                    "market": story.get("market"),
                    "sector": story.get("sector"),
                    "pdf": story.get("pdf"),
                    "is_today": is_today,
                    "badge": "Today's failure story" if is_today else f"{int(year)} case study",
                    "source_count": len(story.get("sources") or []),
                },
            }
        )

    for article in content_library_service.all_articles():
        category = str(article.get("category") or "other")
        tags = ["type:article", f"category:{_slug(category)}"]
        if article.get("market"):
            tags.append(f"market:{str(article['market']).upper()}")
        if article.get("sector"):
            tags.append(f"sector:{_slug(str(article['sector']))}")
        year = article.get("year") or 2000
        items.append(
            {
                "id": f"article:{article.get('slug')}",
                "type": "article",
                "title": article.get("title") or article.get("subject") or "Case study",
                "summary": article.get("dek"),
                "href": f"/articles/{article.get('slug')}",
                "tags": tags,
                "published_at": f"{int(year)}-12-31T00:00:00Z",
                "meta": {
                    "slug": article.get("slug"),
                    "subject": article.get("subject"),
                    "year": article.get("year"),
                    "category": category,
                    "market": article.get("market"),
                    "sector": article.get("sector"),
                    "reading_minutes": article.get("reading_minutes"),
                    "related_story": article.get("related_story"),
                    "pdf": article.get("pdf"),
                    "badge": "Long-read case study",
                },
            }
        )

    for founder in content_library_service.all_founders():
        tags = ["type:founder", "category:founder", f"founder:{_slug(str(founder.get('slug') or ''))}"]
        if founder.get("market"):
            tags.append(f"market:{str(founder['market']).upper()}")
        if founder.get("sector"):
            tags.append(f"sector:{_slug(str(founder['sector']))}")
        items.append(
            {
                "id": f"founder:{founder.get('slug')}",
                "type": "founder",
                "title": f"{founder.get('name')} · {founder.get('company')}",
                "summary": founder.get("summary"),
                "href": f"/founders/{founder.get('slug')}",
                "tags": tags,
                "published_at": _iso(now - timedelta(days=3)),
                "meta": {
                    "slug": founder.get("slug"),
                    "name": founder.get("name"),
                    "company": founder.get("company"),
                    "role": founder.get("role"),
                    "years": founder.get("years"),
                    "market": founder.get("market"),
                    "sector": founder.get("sector"),
                    "reading_minutes": founder.get("reading_minutes"),
                    "badge": "Founder profile",
                },
            }
        )

    screen = await compute_screen(session)
    screen_at = screen.get("screened_at")
    for row in screen.get("results") or []:
        items.append(
            {
                "id": f"screen:{row.get('ticker')}",
                "type": "screen",
                "title": f"{row.get('name')} at {row.get('pe')}× earnings",
                "summary": (
                    f"{row.get('sector')} · market cap {row.get('market_cap'):,.0f} {row.get('currency')} · "
                    f"{row.get('note')}. Screened {screen.get('screened_at', '')[:10]}."
                ),
                "href": "/value-radar",
                "tags": [
                    "type:screen",
                    f"market:{str(row.get('market') or 'US').upper()}",
                    f"sector:{_slug(str(row.get('sector') or 'Industrials'))}",
                ],
                "published_at": screen_at,
                "meta": {
                    "ticker": row.get("ticker"),
                    "market": row.get("market"),
                    "sector": row.get("sector"),
                    "pe": row.get("pe"),
                    "market_cap": row.get("market_cap"),
                    "currency": row.get("currency"),
                    "note": row.get("note"),
                    "badge": "Value Radar",
                },
            }
        )

    company_rows = (await session.execute(select(Company))).scalars().all()
    companies = {company.ticker.upper(): company for company in company_rows if company.ticker}

    filing_events = (
        await session.execute(select(FilingEvent).order_by(desc(FilingEvent.filed_at)).limit(60))
    ).scalars().all()
    for event in filing_events:
        company = companies.get(str(event.ticker or "").upper())
        market = str(event.market or "US").upper()
        sector = (
            sector_label(sic=company.sic, sector_bucket=(company.sector_bucket or "regular"))
            if company
            else "Industrials"
        )
        filed = parse_ts(event.filed_at) or now
        items.append(
            {
                "id": f"filing:{event.market}:{event.ticker}:{event.form}:{event.fiscal_period}",
                "type": "filing",
                "title": f"{event.ticker} filed {event.form} for {event.fiscal_period}",
                "summary": f"{company.name if company else event.ticker} · filed {filed.date().isoformat()} · source {event.source or 'exchange'}.",
                "href": f"/company/{event.ticker}",
                "tags": ["type:filing", f"market:{market}", f"sector:{_slug(sector)}"],
                "published_at": _iso(filed),
                "meta": {
                    "ticker": event.ticker,
                    "market": market,
                    "form": event.form,
                    "fiscal_period": event.fiscal_period,
                    "filed_at": filed.date().isoformat(),
                    "url": event.url,
                    "badge": "New filing",
                },
            }
        )

    if not filing_events:
        legacy = (
            await session.execute(
                select(Filing, Company)
                .join(Company, Filing.company_id == Company.id)
                .order_by(desc(Filing.filing_date))
                .limit(40)
            )
        ).all()
        for filing, company in legacy:
            filed = parse_ts(filing.filing_date) or now
            sector = sector_label(sic=company.sic, sector_bucket=(company.sector_bucket or "regular"))
            items.append(
                {
                    "id": f"filing:US:{company.ticker}:{filing.form}:{filing.fiscal_year}",
                    "type": "filing",
                    "title": f"{company.ticker} filed {filing.form} for {filing.fiscal_year}",
                    "summary": f"{company.name} · filed {filed.date().isoformat()}.",
                    "href": f"/company/{company.ticker}",
                    "tags": ["type:filing", "market:US", f"sector:{_slug(sector)}"],
                    "published_at": _iso(filed),
                    "meta": {
                        "ticker": company.ticker,
                        "market": "US",
                        "form": filing.form,
                        "fiscal_period": str(filing.fiscal_year),
                        "filed_at": filed.date().isoformat(),
                        "badge": "New filing",
                    },
                }
            )

    report_rows = (
        await session.execute(
            select(Company, func.max(Filing.filing_date))
            .join(Filing, Filing.company_id == Company.id)
            .group_by(Company.id)
            .order_by(desc(func.max(Filing.filing_date)))
            .limit(40)
        )
    ).all()
    for company, latest_filed in report_rows:
        if not company.ticker:
            continue
        market = "US"
        sector = sector_label(sic=company.sic, sector_bucket=(company.sector_bucket or "regular"))
        published = parse_ts(latest_filed) or now
        items.append(
            {
                "id": f"report:{company.ticker}",
                "type": "report",
                "title": f"{company.name} ({company.ticker}) company report",
                "summary": f"{sector} · ten-year financial history, peer comparison and a printable report.",
                "href": f"/company/{company.ticker}/report",
                "tags": ["type:report", f"market:{market}", f"sector:{_slug(sector)}"],
                "published_at": _iso(published),
                "meta": {
                    "ticker": company.ticker,
                    "market": market,
                    "sector": sector,
                    "badge": "Company report",
                },
            }
        )

    return items


# A short-lived catalog cache keeps impression logging from rebuilding the feed
# catalog for every card the browser reports as visible.
_CATALOG_TTL_SECONDS = 120
_catalog_cache: Dict[int, Tuple[datetime, List[Dict[str, Any]]]] = {}


def reset_catalog_cache() -> None:
    _catalog_cache.clear()


def _cache_key(session: AsyncSession) -> int:
    try:
        return id(session.bind)
    except Exception:
        return 0


async def cached_catalog(session: AsyncSession) -> List[Dict[str, Any]]:
    key = _cache_key(session)
    hit = _catalog_cache.get(key)
    now = utcnow()
    if hit and (now - hit[0]).total_seconds() < _CATALOG_TTL_SECONDS:
        return hit[1]
    items = await build_catalog(session)
    _catalog_cache[key] = (now, items)
    return items


async def tags_for_content(session: AsyncSession, content_id: str) -> Optional[List[str]]:
    for item in await cached_catalog(session):
        if item.get("id") == content_id:
            return list(item.get("tags") or [])
    return None


# --------------------------------------------------------------------------- #
# profiles / events
# --------------------------------------------------------------------------- #
def _cookie_secure() -> bool:
    return bool(settings.cookie_secure)


async def resolve_profile(
    request: Request, response: Response, session: AsyncSession
) -> Tuple[str, List[str], Optional[User]]:
    user = await user_from_session_token(session, request.cookies.get(settings.session_cookie_name))
    if user is not None:
        profile_key = f"user:{user.id}"
    else:
        anon = request.cookies.get(settings.anon_cookie_name)
        if not anon or not ANON_RE.match(anon):
            anon = secrets.token_urlsafe(24)
            response.set_cookie(
                key=settings.anon_cookie_name,
                value=anon,
                max_age=365 * 24 * 3600,
                httponly=True,
                secure=_cookie_secure(),
                samesite="lax",
                path="/",
            )
        profile_key = f"anon:{anon}"

    profile = await session.scalar(select(FeedProfile).where(FeedProfile.profile_key == profile_key))
    if profile is None:
        profile = FeedProfile(profile_key=profile_key, user_id=user.id if user else None, interests="[]")
        session.add(profile)
        await session.commit()
        await session.refresh(profile)
    try:
        interests = json.loads(profile.interests or "[]")
    except (TypeError, ValueError):
        interests = []
    interests = [item for item in interests if item in INTEREST_BY_ID]
    return profile_key, interests, user


async def save_interests(session: AsyncSession, profile_key: str, interests: Sequence[str]) -> List[str]:
    cleaned = []
    for item in interests:
        if item in INTEREST_BY_ID and item not in cleaned:
            cleaned.append(item)
    profile = await session.scalar(select(FeedProfile).where(FeedProfile.profile_key == profile_key))
    if profile is None:
        profile = FeedProfile(profile_key=profile_key, interests="[]")
        session.add(profile)
    profile.interests = json.dumps(cleaned)
    await session.commit()
    return cleaned


async def record_event(
    session: AsyncSession, profile_key: str, content_id: str, event_type: str, tags: Sequence[str]
) -> None:
    session.add(
        FeedEvent(
            profile_key=profile_key,
            content_id=content_id[:120],
            event_type=event_type,
            tags=json.dumps([str(tag)[:60] for tag in list(tags)[:12]]),
        )
    )
    await session.commit()


async def load_events(
    session: AsyncSession, profile_key: str, before: Optional[datetime] = None
) -> List[Dict[str, Any]]:
    since = (before or utcnow()) - timedelta(days=120)
    query = select(FeedEvent).where(FeedEvent.profile_key == profile_key, FeedEvent.created_at >= since)
    if before is not None:
        query = query.where(FeedEvent.created_at <= before)
    query = query.order_by(desc(FeedEvent.created_at)).limit(2000)
    rows = (await session.execute(query)).scalars().all()
    events = []
    for row in rows:
        try:
            tags = json.loads(row.tags or "[]")
        except (TypeError, ValueError):
            tags = []
        events.append(
            {
                "content_id": row.content_id,
                "event_type": row.event_type,
                "tags": tags,
                "created_at": row.created_at,
            }
        )
    return events


def seen_ids_from_events(events: Sequence[Dict[str, Any]], now: datetime) -> set:
    seen = set()
    for event in events:
        if event.get("event_type") not in ("impression", "click"):
            continue
        created = parse_ts(event.get("created_at"))
        if created is None:
            continue
        if (now - created).total_seconds() <= SEEN_DAYS * 86400:
            seen.add(event.get("content_id"))
    return seen


# --------------------------------------------------------------------------- #
# feed
# --------------------------------------------------------------------------- #
async def get_feed(
    session: AsyncSession,
    profile_key: str,
    interests: Sequence[str],
    cursor: Optional[str] = None,
    limit: int = 12,
) -> Dict[str, Any]:
    offset, snapshot = decode_cursor(cursor)
    snapshot = snapshot or utcnow()
    limit = max(1, min(30, int(limit or 12)))

    events = await load_events(session, profile_key, before=snapshot)
    affinity = compute_affinity(events, interests, now=snapshot)
    seen = seen_ids_from_events(events, snapshot)
    catalog = await cached_catalog(session)
    page, total = rank_items(
        catalog,
        affinity,
        seen_ids=seen,
        now=snapshot,
        limit=limit,
        offset=offset,
        exploration_ratio=settings.feed_exploration_ratio,
        seed=snapshot.date().isoformat(),
    )
    next_offset = offset + len(page)
    return {
        "items": page,
        "next_cursor": encode_cursor(next_offset, snapshot) if next_offset < total else None,
        "total_available": total,
        "generated_at": _iso(utcnow()),
        "interests": list(interests),
        "ranking": {
            "affinity_tags": len(affinity),
            "seen_items": len(seen),
            "exploration_ratio": settings.feed_exploration_ratio,
        },
    }
