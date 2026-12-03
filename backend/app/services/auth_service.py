"""Email-only authentication: magic links, hashed single-use tokens and sessions."""
from __future__ import annotations

import hashlib
import re
import secrets
from datetime import datetime, timedelta, timezone
from typing import Optional, Tuple

from fastapi import Depends, HTTPException, Request
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import settings
from app.database import get_db
from app.models.db_models import AuthToken, User, UserSession

EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[A-Za-z]{2,}$")


class RateLimited(Exception):
    pass


class InvalidEmail(Exception):
    pass


def normalize_email(email: str) -> str:
    value = (email or "").strip().lower()
    if not EMAIL_RE.match(value):
        raise InvalidEmail("Enter a valid email address.")
    return value


def hash_token(raw: str) -> str:
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


def _aware(value: Optional[datetime]) -> Optional[datetime]:
    if value is None:
        return None
    return value if value.tzinfo else value.replace(tzinfo=timezone.utc)


async def request_magic_link(session: AsyncSession, email: str) -> Tuple[str, User]:
    """Create a single-use magic-link token. Returns (raw_token, user)."""
    email = normalize_email(email)
    now = utcnow()
    window_start = now - timedelta(minutes=10)

    recent = await session.scalar(
        select(func.count(AuthToken.id)).where(
            AuthToken.email == email, AuthToken.created_at >= window_start
        )
    )
    if (recent or 0) >= settings.magic_link_rate_limit:
        raise RateLimited("Too many sign-in links requested. Try again in a few minutes.")

    user = await session.scalar(select(User).where(User.email == email))
    if user is None:
        user = User(email=email)
        session.add(user)
        await session.flush()

    raw = secrets.token_urlsafe(32)
    session.add(
        AuthToken(
            user_id=user.id,
            email=email,
            token_hash=hash_token(raw),
            purpose="magic_link",
            expires_at=now + timedelta(minutes=settings.magic_link_ttl_minutes),
        )
    )
    await session.commit()
    return raw, user


async def verify_magic_link(session: AsyncSession, raw_token: str) -> Optional[Tuple[User, str]]:
    """Consume a magic-link token and create a session. Returns (user, session_token)."""
    if not raw_token:
        return None
    token = await session.scalar(
        select(AuthToken).where(AuthToken.token_hash == hash_token(raw_token))
    )
    if token is None or token.used_at is not None or token.purpose != "magic_link":
        return None
    if _aware(token.expires_at) <= utcnow():
        return None

    token.used_at = utcnow()
    user = await session.get(User, token.user_id)
    if user is None or not user.is_active:
        await session.commit()
        return None

    raw_session = secrets.token_urlsafe(32)
    session.add(
        UserSession(
            user_id=user.id,
            token_hash=hash_token(raw_session),
            expires_at=utcnow() + timedelta(days=settings.session_ttl_days),
        )
    )
    await session.commit()
    return user, raw_session


async def user_from_session_token(session: AsyncSession, raw_token: Optional[str]) -> Optional[User]:
    if not raw_token:
        return None
    row = await session.scalar(
        select(UserSession).where(UserSession.token_hash == hash_token(raw_token))
    )
    if row is None or _aware(row.expires_at) <= utcnow():
        return None
    return await session.get(User, row.user_id)


async def logout_session(session: AsyncSession, raw_token: Optional[str]) -> None:
    if not raw_token:
        return
    row = await session.scalar(
        select(UserSession).where(UserSession.token_hash == hash_token(raw_token))
    )
    if row is not None:
        await session.delete(row)
        await session.commit()


async def get_current_user(
    request: Request, session: AsyncSession = Depends(get_db)
) -> User:
    user = await user_from_session_token(
        session, request.cookies.get(settings.session_cookie_name)
    )
    if user is None:
        raise HTTPException(status_code=401, detail="Not signed in.")
    return user


def set_session_cookie(response, raw_token: str) -> None:
    response.set_cookie(
        key=settings.session_cookie_name,
        value=raw_token,
        max_age=settings.session_ttl_days * 24 * 3600,
        httponly=True,
        secure=settings.cookie_secure,
        samesite=settings.cookie_samesite,
        path="/",
    )


def clear_session_cookie(response) -> None:
    response.delete_cookie(
        key=settings.session_cookie_name,
        path="/",
        secure=settings.cookie_secure,
        samesite=settings.cookie_samesite,
    )
