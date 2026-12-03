"""Email-only accounts: request a magic link, verify it, read/close the session."""
from __future__ import annotations

import html
import logging
from urllib.parse import quote

from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.responses import JSONResponse, RedirectResponse
from pydantic import BaseModel, Field
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import settings
from app.database import get_db
from app.models.db_models import User
from app.services.auth_service import (
    InvalidEmail,
    RateLimited,
    clear_session_cookie,
    get_current_user,
    logout_session,
    request_magic_link,
    set_session_cookie,
    verify_magic_link,
)
from app.services.mailer_service import send_email

logger = logging.getLogger(__name__)

router = APIRouter(tags=["auth"])


class MagicLinkBody(BaseModel):
    email: str = Field(..., max_length=320)


def _login_url(token: str) -> str:
    return f"{settings.api_base_url.rstrip('/')}/api/auth/verify?token={quote(token)}"


def _magic_link_email(email: str, link: str) -> tuple[str, str, str]:
    subject = "Your COMLB sign-in link"
    text = (
        "Sign in to COMLB\n\n"
        f"Open this link to finish signing in:\n{link}\n\n"
        f"The link works once and expires in {settings.magic_link_ttl_minutes} minutes. "
        "If you did not request it, you can ignore this email."
    )
    html_body = f"""\
<!doctype html>
<html><body style="margin:0;padding:24px;background:#0b1120;font-family:-apple-system,Segoe UI,Roboto,Helvetica,Arial,sans-serif;color:#e2e8f0;">
  <div style="max-width:520px;margin:0 auto;background:#111827;border:1px solid #1f2937;border-radius:16px;padding:28px;">
    <div style="font-size:12px;letter-spacing:.16em;text-transform:uppercase;color:#60a5fa;">COMLB</div>
    <h1 style="font-size:22px;margin:10px 0 12px;color:#f8fafc;">Sign in to your account</h1>
    <p style="font-size:14px;line-height:1.6;color:#94a3b8;margin:0 0 20px;">
      Use the button below to sign in. The link works once and expires in
      {settings.magic_link_ttl_minutes} minutes.
    </p>
    <p style="margin:0 0 22px;">
      <a href="{html.escape(link)}" style="display:inline-block;background:#2563eb;color:#fff;text-decoration:none;padding:12px 20px;border-radius:10px;font-weight:600;font-size:14px;">Sign in to COMLB</a>
    </p>
    <p style="font-size:12px;line-height:1.6;color:#64748b;margin:0 0 8px;">If the button does not work, copy this link into your browser:</p>
    <p style="font-size:12px;line-height:1.5;color:#94a3b8;word-break:break-all;margin:0 0 18px;">{html.escape(link)}</p>
    <p style="font-size:12px;line-height:1.6;color:#64748b;margin:0;">
      You are receiving this because someone asked to sign in to COMLB with {html.escape(email)}.
      If that was not you, you can ignore this email.
    </p>
  </div>
</body></html>"""
    return subject, html_body, text


@router.post("/api/auth/request-link")
async def request_link(body: MagicLinkBody, session: AsyncSession = Depends(get_db)):
    try:
        raw_token, user = await request_magic_link(session, body.email)
    except InvalidEmail:
        raise HTTPException(status_code=400, detail="Enter a valid email address.")
    except RateLimited as exc:
        raise HTTPException(status_code=429, detail=str(exc))

    subject, html_body, text = _magic_link_email(user.email, _login_url(raw_token))
    result = send_email(user.email, subject, html_body, text=text)
    if not result.get("ok"):
        logger.error("Magic-link email failed for %s: %s", user.email, result.get("error"))
        raise HTTPException(status_code=502, detail="Could not send the sign-in email. Try again shortly.")

    return {
        "ok": True,
        "message": "If that address is valid, a sign-in link is on its way.",
        "mode": result.get("mode"),
    }


@router.get("/api/auth/verify")
async def verify(token: str = "", session: AsyncSession = Depends(get_db)):
    result = await verify_magic_link(session, token)
    if result is None:
        target = f"{settings.frontend_base_url.rstrip('/')}/login?error=invalid"
        return RedirectResponse(target, status_code=302)

    user, raw_session = result
    target = f"{settings.frontend_base_url.rstrip('/')}/watchlist?welcome=1"
    response = RedirectResponse(target, status_code=302)
    set_session_cookie(response, raw_session)
    logger.info("Magic link verified for %s", user.email)
    return response


@router.get("/api/me")
async def me(user: User = Depends(get_current_user)):
    return {"authenticated": True, "email": user.email}


@router.post("/api/auth/logout")
async def logout(request: Request, session: AsyncSession = Depends(get_db)):
    await logout_session(session, request.cookies.get(settings.session_cookie_name))
    response = JSONResponse({"ok": True})
    clear_session_cookie(response)
    return response
