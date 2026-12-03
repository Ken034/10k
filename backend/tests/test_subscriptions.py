"""Subscription-loop tests: magic links, watchlists, filing dedupe, mail and PDF."""
from __future__ import annotations

import asyncio
import os
import re
import shutil
import subprocess
from datetime import datetime, timedelta, timezone
from email import message_from_bytes, policy
from pathlib import Path

import pytest
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

os.environ.setdefault("DATABASE_URL", "sqlite+aiosqlite:////tmp/comlb-test-bootstrap.db")

from app.database import Base  # noqa: E402
from app.models.db_models import (  # noqa: E402
    AuthToken,
    FilingEvent,
    Notification,
    UserSession,
    WatchlistItem,
)
from app.services import auth_service, notification_service, watchlist_service  # noqa: E402
from app.services.filing_watcher_service import upsert_filing_event  # noqa: E402
from app.services.mailer_service import send_email  # noqa: E402
from app.services.report_pdf_service import render_report_pdf  # noqa: E402
from app.services.unsubscribe_service import parse_unsubscribe, sign_unsubscribe  # noqa: E402
from app.config import settings  # noqa: E402


def run(coro):
    return asyncio.run(coro)


async def _session_factory(tmp_path):
    engine = create_async_engine(
        f"sqlite+aiosqlite:///{tmp_path / 'subscriptions.db'}",
        connect_args={"timeout": 30.0},
    )
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    factory = async_sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)
    return engine, factory


def _filed_at(days_ago: int = 1) -> datetime:
    return datetime.now(timezone.utc) - timedelta(days=days_ago)


# --------------------------------------------------------------------------- #
# Magic links
# --------------------------------------------------------------------------- #
def test_magic_link_is_single_use_and_creates_session(tmp_path):
    async def scenario():
        engine, Session = await _session_factory(tmp_path)
        async with Session() as session:
            raw, user = await auth_service.request_magic_link(session, "  User@Example.com ")
            assert user.email == "user@example.com"

            token = await session.scalar(select(AuthToken))
            assert token is not None
            assert token.token_hash == auth_service.hash_token(raw)
            assert token.token_hash != raw

            verified = await auth_service.verify_magic_link(session, raw)
            assert verified is not None
            signed_in, raw_session = verified
            assert signed_in.id == user.id
            assert await session.scalar(select(func.count(UserSession.id))) == 1

            assert await auth_service.verify_magic_link(session, raw) is None

            current = await auth_service.user_from_session_token(session, raw_session)
            assert current is not None and current.id == user.id

            await auth_service.logout_session(session, raw_session)
            assert await auth_service.user_from_session_token(session, raw_session) is None
        await engine.dispose()

    run(scenario())


def test_magic_link_expires(tmp_path):
    async def scenario():
        engine, Session = await _session_factory(tmp_path)
        async with Session() as session:
            raw, _user = await auth_service.request_magic_link(session, "expired@example.com")
            token = await session.scalar(select(AuthToken))
            token.expires_at = datetime.now(timezone.utc) - timedelta(minutes=1)
            await session.commit()
            assert await auth_service.verify_magic_link(session, raw) is None
        await engine.dispose()

    run(scenario())


def test_magic_link_rate_limit(tmp_path, monkeypatch):
    monkeypatch.setattr(settings, "magic_link_rate_limit", 3)

    async def scenario():
        engine, Session = await _session_factory(tmp_path)
        async with Session() as session:
            for _ in range(3):
                await auth_service.request_magic_link(session, "limit@example.com")
            with pytest.raises(auth_service.RateLimited):
                await auth_service.request_magic_link(session, "limit@example.com")
        await engine.dispose()

    run(scenario())


def test_invalid_email_rejected(tmp_path):
    async def scenario():
        engine, Session = await _session_factory(tmp_path)
        async with Session() as session:
            with pytest.raises(auth_service.InvalidEmail):
                await auth_service.request_magic_link(session, "not-an-email")
        await engine.dispose()

    run(scenario())


# --------------------------------------------------------------------------- #
# Watchlist
# --------------------------------------------------------------------------- #
def test_watchlist_add_is_idempotent_and_remove(tmp_path):
    async def scenario():
        engine, Session = await _session_factory(tmp_path)
        async with Session() as session:
            _raw, user = await auth_service.request_magic_link(session, "watch@example.com")

            first = await watchlist_service.add_watchlist_item(
                session, user, "aapl", company_name="Apple Inc."
            )
            assert first["ticker"] == "AAPL"
            assert first["market"] == "US"
            assert first["created"] is True

            second = await watchlist_service.add_watchlist_item(
                session, user, "AAPL", company_name="Apple Inc."
            )
            assert second["created"] is False
            assert await session.scalar(select(func.count(WatchlistItem.id))) == 1

            items = await watchlist_service.list_watchlist(session, user)
            assert items[0]["company_name"] == "Apple Inc."

            assert await watchlist_service.remove_watchlist_item(session, user, "aapl") is True
            assert await watchlist_service.list_watchlist(session, user) == []
        await engine.dispose()

    run(scenario())


def test_watchlist_market_detection():
    assert watchlist_service.market_for_ticker("0700.HK") == "HK"
    assert watchlist_service.market_for_ticker("600519.SS") == "CN"
    assert watchlist_service.market_for_ticker("AAPL") == "US"
    assert watchlist_service.normalize_watch_ticker("0700.hk") == "0700.HK"


def test_unsubscribe_token_round_trip():
    token = sign_unsubscribe(42, "aapl")
    assert parse_unsubscribe(token) == (42, "AAPL")
    assert parse_unsubscribe(token[:-2] + "xx") is None
    assert parse_unsubscribe("") is None


# --------------------------------------------------------------------------- #
# Filing dedupe
# --------------------------------------------------------------------------- #
def _filing(period: str = "2024", form: str = "10-K", ticker: str = "AAPL"):
    return {
        "ticker": ticker,
        "market": "US",
        "form": form,
        "fiscal_period": period,
        "filed_at": _filed_at(1),
        "url": f"https://www.sec.gov/example/{ticker}-{period}",
        "accession": f"0000000000-25-00000{period[-1]}",
        "source": "SEC",
    }


def test_filing_event_dedupes_same_market_form_period(tmp_path):
    async def scenario():
        engine, Session = await _session_factory(tmp_path)
        async with Session() as session:
            first = await upsert_filing_event(session, _filing())
            assert first is not None
            second = await upsert_filing_event(session, _filing())
            assert second is None
            assert await session.scalar(select(func.count(FilingEvent.id))) == 1

            different_form = await upsert_filing_event(session, _filing(form="20-F"))
            assert different_form is not None
        await engine.dispose()

    run(scenario())


# --------------------------------------------------------------------------- #
# Mail and PDF
# --------------------------------------------------------------------------- #
def test_dryrun_mailer_writes_well_formed_eml_with_pdf(tmp_path, monkeypatch):
    monkeypatch.setattr(settings, "mailer", "dryrun")
    monkeypatch.setattr(settings, "mail_dryrun_dir", str(tmp_path))

    result = send_email(
        "reader@example.com",
        "AAPL 2024 annual report",
        "<p>Hello from COMLB</p>",
        "Hello from COMLB",
        [("AAPL-2024-report.pdf", b"%PDF-1.4\n%%EOF\n", "application/pdf")],
    )
    assert result["ok"] is True
    assert result["mode"] == "dryrun"

    message = message_from_bytes(Path(result["path"]).read_bytes(), policy=policy.default)
    assert message["To"] == "reader@example.com"
    assert message["Subject"] == "AAPL 2024 annual report"
    assert message.get_body(preferencelist=("html",)) is not None

    attachments = list(message.iter_attachments())
    assert len(attachments) == 1
    assert attachments[0].get_filename() == "AAPL-2024-report.pdf"
    assert attachments[0].get_content_type() == "application/pdf"
    assert attachments[0].get_content().startswith(b"%PDF")


def _minimal_report():
    years = list(range(2015, 2025))
    values = [100.0 + i * 10 for i in range(len(years))]
    return {
        "meta": {
            "ticker": "AAPL",
            "name": "Apple Inc.",
            "exchange": "NASDAQ",
            "sector": "industrial",
            "trading_currency": "USD",
            "reporting_currency": "USD",
            "fx_to_trading": 1.0,
            "as_of": "2026-01-01T00:00:00+00:00",
            "partial": False,
            "missing": [],
        },
        "quote": {
            "price": 227.5,
            "market_cap": 3.4e12,
            "eps_ttm": 6.3,
            "dps_ttm": 1.0,
            "book_value_per_share": 3.8,
            "beta": 1.2,
            "week52_low": 160.0,
            "week52_high": 260.0,
            "as_of": "2026-01-01",
        },
        "history": {
            "fiscal_years": years,
            "annual_flags": [True] * len(years),
            "per_share": {
                "eps": [6.0 + i * 0.1 for i in range(len(years))],
                "dps": [1.0] * len(years),
                "bvps": [4.0] * len(years),
                "sales_ps": [25.0] * len(years),
                "cfps": [7.0] * len(years),
            },
            "income": {
                "revenue": values,
                "operating_income": [30.0] * len(years),
                "net_income": [25.0] * len(years),
                "pretax_income": [30.0] * len(years),
                "tax_rate": [16.0] * len(years),
                "operating_margin": [20.0] * len(years),
                "net_margin": [17.0] * len(years),
            },
            "balance": {"total_debt": [50.0] * len(years), "equity": [60.0] * len(years)},
            "ratios": {"roe": [30.0] * len(years), "roic": [25.0] * len(years), "payout": [16.0] * len(years)},
            "cashflow": {
                "cfo": [40.0] * len(years),
                "capex": [-5.0] * len(years),
                "fcf": [35.0] * len(years),
            },
        },
        "growth": {
            "eps": {"y1": 5.0, "y3": 5.0, "y5": 5.0, "y10": None},
            "revenue": {"y1": 4.0, "y3": 4.0, "y5": 4.0, "y10": None},
            "dps": {"y1": 4.0, "y3": 4.0, "y5": 4.0, "y10": None},
            "book": {"y1": 3.0, "y3": 3.0, "y5": 3.0, "y10": None},
            "net_income": {"y1": 4.0, "y3": 4.0, "y5": 4.0, "y10": None},
        },
        "valuation": {
            "pe": 36.1,
            "pb": 60.2,
            "ps": 8.8,
            "dividend_yield": 0.44,
            "earnings_yield": 2.8,
            "pe_band_model": [28.0, 32.0],
            "target": {
                "low": 200.0,
                "mid": 230.0,
                "high": 260.0,
                "annualized_return_pct": 0.4,
                "rating": 3,
                "rating_label": "Neutral",
                "confidence": "medium",
            },
            "scenarios": {
                "bear": {"growth_pct": 1.0, "eps": 6.5, "price": 200.0},
                "base": {"growth_pct": 4.0, "eps": 7.1, "price": 230.0},
                "bull": {"growth_pct": 7.0, "eps": 7.8, "price": 260.0},
            },
            "assumptions": {"payout_used_pct": 16.0, "terminal_growth_pct": 2.5},
            "projection_years": [
                {"year": 2025, "eps": 7.1, "pe": 32.0, "price": 230.0},
                {"year": 2026, "eps": 7.4, "pe": 32.0, "price": 240.0},
                {"year": 2027, "eps": 7.7, "pe": 32.0, "price": 250.0},
            ],
        },
        "business": {"summary": "Consumer electronics.", "industry": "Hardware", "website": "apple.com"},
        "footnotes": ["Model estimate, not investment advice."],
        "missing_fields": [],
        "missing": {},
    }


def _page_count(pdf: bytes):
    if shutil.which("pdfinfo"):
        proc = subprocess.run(["pdfinfo", "-"], input=pdf, capture_output=True, timeout=30)
        match = re.search(rb"Pages:\s+(\d+)", proc.stdout)
        if match:
            return int(match.group(1))
    matches = re.findall(rb"/Type\s*/Page(?!s)", pdf)
    return len(matches) or None


def test_report_pdf_smoke_is_single_page():
    rendered = render_report_pdf(_minimal_report())
    assert rendered["ok"] is True
    pdf = rendered["bytes"]
    assert pdf.startswith(b"%PDF")
    assert len(pdf) > 1000
    pages = _page_count(pdf)
    if pages is not None:
        assert pages == 1


def test_notifications_send_once_per_user_company_period(tmp_path, monkeypatch):
    async def scenario():
        engine, Session = await _session_factory(tmp_path)
        async with Session() as session:
            _raw, user = await auth_service.request_magic_link(session, "alert@example.com")
            await watchlist_service.add_watchlist_item(
                session, user, "AAPL", company_name="Apple Inc."
            )
            assert await upsert_filing_event(session, _filing(form="10-K")) is not None
            assert await upsert_filing_event(session, _filing(form="20-F")) is not None

            sent = []

            async def fake_report(_session, _ticker):
                return _minimal_report()

            def fake_pdf(_report):
                return {"ok": True, "bytes": b"%PDF-1.4\n%%EOF\n", "engine": "test"}

            def fake_send(to, subject, html, text=None, attachments=None):
                sent.append(
                    {"to": to, "subject": subject, "html": html, "attachments": attachments or []}
                )
                return {"ok": True, "mode": "dryrun", "path": "/tmp/fake.eml"}

            monkeypatch.setattr(notification_service, "get_report_for_ticker", fake_report)
            monkeypatch.setattr(notification_service, "render_report_pdf", fake_pdf)
            monkeypatch.setattr(notification_service, "send_email", fake_send)

            first = await notification_service.process_notifications(session, days=30)
            assert first["emails"] == 1
            assert first["dryrun"] == 1
            assert len(sent) == 1
            assert sent[0]["to"] == "alert@example.com"
            assert "AAPL" in sent[0]["subject"]
            assert "unsubscribe" in sent[0]["html"].lower()
            assert len(sent[0]["attachments"]) == 1
            assert sent[0]["attachments"][0][1].startswith(b"%PDF")

            second = await notification_service.process_notifications(session, days=30)
            assert second["emails"] == 0
            assert second["skipped"] == 2
            assert len(sent) == 1
            assert await session.scalar(select(func.count(Notification.id))) == 1
        await engine.dispose()

    run(scenario())
