"""One-click unsubscribe from a single company's annual-report alerts."""
from __future__ import annotations

import html

from fastapi import APIRouter, Depends, Query
from fastapi.responses import HTMLResponse
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import settings
from app.database import get_db
from app.models.db_models import WatchlistItem
from app.services.unsubscribe_service import parse_unsubscribe
from app.services.watchlist_service import remove_watchlist_by_id

router = APIRouter(prefix="/api/unsubscribe", tags=["subscriptions"])


def _page(title: str, body: str, status_code: int = 200) -> HTMLResponse:
    document = f"""\
<!doctype html>
<html lang="en">
<head>
  <meta charset="utf-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1" />
  <title>{html.escape(title)} · COMLB</title>
  <style>
    :root {{ color-scheme: dark; }}
    * {{ box-sizing: border-box; }}
    body {{
      margin: 0; min-height: 100vh; display: flex; align-items: center; justify-content: center;
      padding: 24px; background: #020617; color: #e2e8f0;
      font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, Helvetica, Arial, sans-serif;
    }}
    .card {{
      width: 100%; max-width: 520px; background: #0f172a; border: 1px solid #1e293b;
      border-radius: 18px; padding: 32px; box-shadow: 0 24px 60px rgba(0,0,0,.45);
    }}
    .brand {{ font-size: 11px; letter-spacing: .18em; text-transform: uppercase; color: #60a5fa; font-weight: 700; }}
    h1 {{ font-size: 24px; line-height: 1.25; margin: 12px 0 10px; color: #f8fafc; }}
    p {{ font-size: 14px; line-height: 1.65; color: #94a3b8; margin: 0 0 14px; }}
    .ticker {{ color: #fbbf24; font-weight: 600; }}
    a.button {{
      display: inline-block; margin-top: 8px; padding: 11px 18px; border-radius: 10px;
      background: #2563eb; color: #fff; text-decoration: none; font-size: 14px; font-weight: 600;
    }}
    a.button:hover {{ background: #1d4ed8; }}
    .muted {{ color: #64748b; font-size: 12px; margin-top: 18px; }}
  </style>
</head>
<body>
  <main class="card">
    <div class="brand">COMLB</div>
    {body}
  </main>
</body>
</html>"""
    return HTMLResponse(document, status_code=status_code)


@router.get("")
async def unsubscribe(token: str = Query(default=""), session: AsyncSession = Depends(get_db)):
    parsed = parse_unsubscribe(token)
    if parsed is None:
        return _page(
            "Invalid unsubscribe link",
            "<h1>This link is not valid</h1>"
            "<p>The unsubscribe link is malformed or was truncated by your email client. "
            "You can manage your alerts from your watchlist instead.</p>"
            f'<a class="button" href="{html.escape(settings.frontend_base_url.rstrip("/"))}/watchlist">Open my watchlist</a>',
            status_code=400,
        )

    user_id, ticker = parsed
    item = await session.scalar(
        select(WatchlistItem).where(
            WatchlistItem.user_id == user_id, WatchlistItem.ticker == ticker
        )
    )
    label = item.company_name if item and item.company_name else ticker
    removed = await remove_watchlist_by_id(session, user_id, ticker)
    frontend = html.escape(settings.frontend_base_url.rstrip("/"))

    if removed:
        body = (
            f"<h1>You're unsubscribed</h1>"
            f'<p>Annual-report alerts for <span class="ticker">{html.escape(label)} ({html.escape(ticker)})</span> '
            "have been turned off. Other companies on your watchlist are unchanged.</p>"
            f'<a class="button" href="{frontend}/watchlist">Manage my watchlist</a>'
            '<p class="muted">Changed your mind? Open the company page and follow it again at any time.</p>'
        )
    else:
        body = (
            f"<h1>Already unsubscribed</h1>"
            f'<p>You are not currently following <span class="ticker">{html.escape(ticker)}</span>, '
            "so there is nothing left to turn off.</p>"
            f'<a class="button" href="{frontend}/watchlist">Open my watchlist</a>'
        )
    return _page("Unsubscribed", body)
