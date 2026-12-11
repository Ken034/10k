"""Send one email per user/company/fiscal-period when a new filing lands."""
from __future__ import annotations

import asyncio
import html
import logging
from datetime import datetime, timedelta, timezone
from typing import Any, Dict, List, Optional, Tuple
from urllib.parse import quote

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import settings
from app.models.db_models import FilingEvent, Notification, User, WatchlistItem
from app.services.mailer_service import send_email
from app.services.report_data_service import get_report_for_ticker
from app.services.report_pdf_service import render_report_pdf
from app.services.unsubscribe_service import sign_unsubscribe

logger = logging.getLogger(__name__)


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


def _fmt_num(value: Any, digits: int = 2) -> str:
    try:
        number = float(value)
    except (TypeError, ValueError):
        return "–"
    if number != number:
        return "–"
    return f"{number:,.{digits}f}"


def _fmt_pct(value: Any, digits: int = 1) -> str:
    try:
        number = float(value)
    except (TypeError, ValueError):
        return "–"
    if number != number:
        return "–"
    return f"{number:.{digits}f}%"


def _compact_money(value: Any, currency: str) -> str:
    try:
        number = float(value)
    except (TypeError, ValueError):
        return "–"
    symbol = {"USD": "$", "HKD": "HK$", "CNY": "RMB ", "EUR": "€", "GBP": "£"}.get(
        (currency or "").upper(), f"{currency} " if currency else ""
    )
    for divisor, suffix in ((1e12, "T"), (1e9, "B"), (1e6, "M")):
        if abs(number) >= divisor:
            return f"{symbol}{number / divisor:,.2f}{suffix}"
    return f"{symbol}{number:,.0f}"


def _filing_label(event: FilingEvent) -> str:
    if event.form == "10-K":
        return "10-K annual report"
    if event.form == "20-F":
        return "20-F annual report"
    if event.form == "10-Q":
        return "10-Q quarterly report"
    if event.form == "ANNUAL RESULTS":
        return "annual results announcement"
    return "annual report"


def _unsubscribe_url(user_id: int, ticker: str) -> str:
    token = sign_unsubscribe(user_id, ticker)
    return f"{settings.api_base_url.rstrip('/')}/api/unsubscribe?token={quote(token)}"


def _metrics_rows(report: Dict[str, Any]) -> List[Tuple[str, str]]:
    quote = report.get("quote") or {}
    valuation = report.get("valuation") or {}
    target = valuation.get("target") or {}
    currency = (report.get("meta") or {}).get("trading_currency") or quote.get("currency") or ""
    rows = [
        ("Price", f"{_fmt_num(quote.get('price'))} {currency}".strip()),
        ("Market cap", _compact_money(quote.get("market_cap"), currency)),
        ("P/E", _fmt_num(valuation.get("pe"), 1)),
        ("P/B", _fmt_num(valuation.get("pb"), 2)),
        ("Dividend yield", _fmt_pct(valuation.get("dividend_yield"))),
    ]
    if target.get("rating"):
        rows.append(
            (
                "COMLB rating",
                f"{target.get('rating')}/5 · {target.get('rating_label') or 'Rated'}",
            )
        )
    if target.get("low") is not None:
        rows.append(
            (
                "3-year target",
                f"{_fmt_num(target.get('low'))} / {_fmt_num(target.get('mid'))} / "
                f"{_fmt_num(target.get('high'))} {currency}".strip(),
            )
        )
    return rows


def build_notification_email(
    user: User, item: WatchlistItem, event: FilingEvent, report: Optional[Dict[str, Any]]
) -> Tuple[str, str, str]:
    ticker = event.ticker
    name = item.company_name or ticker
    period = event.fiscal_period
    label = _filing_label(event)
    filing_url = event.url or settings.frontend_base_url
    unsubscribe = _unsubscribe_url(user.id, ticker)
    report_url = f"{settings.frontend_base_url.rstrip('/')}/company/{quote(ticker)}/report"
    subject = f"{ticker} · {period} {label} is available"

    rows = _metrics_rows(report) if report else []
    metric_html = ""
    if rows:
        cells = "".join(
            f'<tr><td style="padding:7px 0;color:#94a3b8;font-size:13px;">{html.escape(key)}</td>'
            f'<td style="padding:7px 0;color:#e2e8f0;font-size:13px;text-align:right;font-weight:600;">'
            f"{html.escape(value)}</td></tr>"
            for key, value in rows
        )
        metric_html = (
            '<table role="presentation" width="100%" cellspacing="0" cellpadding="0" '
            'style="margin:18px 0 6px;border-top:1px solid #1f2937;">'
            f"{cells}</table>"
        )

    attachment_note = (
        "The latest one-page COMLB report is attached as a PDF."
        if report
        else "The one-page PDF could not be built from the available statements; the filing link below is authoritative."
    )

    html_body = f"""\
<!doctype html>
<html><body style="margin:0;padding:24px;background:#020617;font-family:'Courier New',Courier,monospace;color:#e2e8f0;">
  <div style="max-width:560px;margin:0 auto;background:#0f172a;border:1px solid #1e293b;border-radius:16px;padding:28px;">
    <div style="font-size:11px;letter-spacing:.18em;text-transform:uppercase;color:#60a5fa;font-weight:700;">COMLB filing alert</div>
    <h1 style="font-size:22px;line-height:1.3;margin:10px 0 8px;color:#f8fafc;">{html.escape(name)} filed its {html.escape(period)} {html.escape(label)}</h1>
    <p style="font-size:14px;line-height:1.65;color:#94a3b8;margin:0 0 8px;">
      {html.escape(ticker)} published a new filing on
      {html.escape(event.filed_at.strftime('%d %b %Y') if event.filed_at else 'a recent date')}.
      {html.escape(attachment_note)}
    </p>
    {metric_html}
    <p style="margin:22px 0 10px;">
      <a href="{html.escape(filing_url)}" style="display:inline-block;background:#2563eb;color:#fff;text-decoration:none;padding:11px 18px;border-radius:10px;font-weight:600;font-size:14px;">Open the original filing</a>
    </p>
    <p style="margin:0 0 18px;">
      <a href="{html.escape(report_url)}" style="color:#93c5fd;font-size:13px;">View the one-page report online</a>
    </p>
    <p style="font-size:12px;line-height:1.6;color:#64748b;margin:0;border-top:1px solid #1f2937;padding-top:16px;">
      You are receiving this because you follow {html.escape(ticker)} on COMLB.
      <a href="{html.escape(unsubscribe)}" style="color:#94a3b8;">Unsubscribe from {html.escape(ticker)} alerts</a>.
      This alert is informational and is not investment advice.
    </p>
  </div>
</body></html>"""

    metric_text = "\n".join(f"  {key}: {value}" for key, value in rows)
    text = (
        f"COMLB filing alert\n\n"
        f"{name} ({ticker}) filed its {period} {label}.\n"
        f"{attachment_note}\n\n"
        f"{metric_text}\n\n"
        f"Original filing: {filing_url}\n"
        f"One-page report: {report_url}\n\n"
        f"You are receiving this because you follow {ticker} on COMLB.\n"
        f"Unsubscribe from {ticker} alerts: {unsubscribe}\n"
    )
    return subject, html_body, text


async def _subscribers(session: AsyncSession, ticker: str) -> List[Tuple[User, WatchlistItem]]:
    rows = (
        await session.execute(
            select(User, WatchlistItem)
            .join(WatchlistItem, WatchlistItem.user_id == User.id)
            .where(WatchlistItem.ticker == ticker, User.is_active == True)  # noqa: E712
        )
    ).all()
    return [(user, item) for user, item in rows]


async def _claim_notification(
    session: AsyncSession, user: User, event: FilingEvent
) -> Optional[Notification]:
    existing = await session.scalar(
        select(Notification.id).where(
            Notification.user_id == user.id,
            Notification.ticker == event.ticker,
            Notification.fiscal_period == event.fiscal_period,
        )
    )
    if existing is not None:
        return None

    note = Notification(
        user_id=user.id,
        filing_event_id=event.id,
        ticker=event.ticker,
        fiscal_period=event.fiscal_period,
        status="pending",
    )
    session.add(note)
    try:
        await session.commit()
    except IntegrityError:
        await session.rollback()
        return None
    return note


async def process_notifications(
    session: AsyncSession, days: Optional[int] = None
) -> Dict[str, Any]:
    """Send alerts for filings inside the lookback window.

    Dedupe is enforced twice: a pre-check here and the unique constraint on
    notifications(user_id, ticker, fiscal_period). A claimed row is written
    before the email goes out, so a retry can never send the same period twice.
    """
    lookback = days or settings.watcher_lookback_days
    cutoff = utcnow() - timedelta(days=lookback)
    events = (
        await session.scalars(
            select(FilingEvent)
            .where(FilingEvent.filed_at >= cutoff)
            .order_by(FilingEvent.filed_at)
        )
    ).all()

    summary: Dict[str, Any] = {
        "events": len(events),
        "emails": 0,
        "sent": 0,
        "dryrun": 0,
        "failed": 0,
        "skipped": 0,
        "deliveries": [],
    }

    for event in events:
        subscribers = await _subscribers(session, event.ticker)
        if not subscribers:
            continue

        report: Optional[Dict[str, Any]] = None
        pdf_bytes: Optional[bytes] = None
        pdf_engine: Optional[str] = None
        try:
            report = await get_report_for_ticker(session, event.ticker)
        except Exception as exc:  # noqa: BLE001
            logger.warning("Report build failed for %s: %s", event.ticker, exc)

        if report:
            try:
                rendered = await asyncio.to_thread(render_report_pdf, report)
                if rendered.get("ok"):
                    pdf_bytes = rendered.get("bytes")
                    pdf_engine = rendered.get("engine")
            except Exception as exc:  # noqa: BLE001
                logger.warning("PDF render failed for %s: %s", event.ticker, exc)

        for user, item in subscribers:
            note = await _claim_notification(session, user, event)
            if note is None:
                summary["skipped"] += 1
                continue

            subject, html_body, text_body = build_notification_email(user, item, event, report)
            attachments = []
            if pdf_bytes:
                attachments.append(
                    (f"{event.ticker}-{event.fiscal_period}-report.pdf", pdf_bytes, "application/pdf")
                )
            try:
                result = await asyncio.to_thread(
                    send_email, user.email, subject, html_body, text_body, attachments
                )
            except Exception as exc:  # noqa: BLE001
                result = {"ok": False, "mode": settings.mailer, "error": str(exc)}

            summary["emails"] += 1
            if result.get("ok"):
                mode = result.get("mode")
                note.status = "dryrun" if mode == "dryrun" else "sent"
                note.detail = result.get("path") or result.get("id") or pdf_engine
                if mode == "dryrun":
                    summary["dryrun"] += 1
                else:
                    summary["sent"] += 1
            else:
                note.status = "failed"
                note.detail = result.get("error") or "unknown delivery error"
                summary["failed"] += 1

            await session.commit()
            summary["deliveries"].append(
                {
                    "ticker": event.ticker,
                    "email": user.email,
                    "fiscal_period": event.fiscal_period,
                    "status": note.status,
                    "detail": note.detail,
                    "pdf_engine": pdf_engine,
                }
            )

    return summary
