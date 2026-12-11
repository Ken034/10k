"""Quarterly (10-Q) filing alerts alongside the annual 10-K path."""
from __future__ import annotations

import asyncio
from datetime import datetime, timedelta, timezone

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from app.database import Base
from app.models.db_models import FilingEvent, Notification
from app.services import auth_service, filing_watcher_service, notification_service, watchlist_service
from app.services.filing_watcher_service import _period_for, upsert_filing_event


def run(coro):
    return asyncio.run(coro)


async def _session_factory(tmp_path):
    engine = create_async_engine(f"sqlite+aiosqlite:///{tmp_path / 'filings.db'}")
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    factory = async_sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)
    return engine, factory


def _filed_at(days_ago: int = 1) -> datetime:
    return datetime.now(timezone.utc) - timedelta(days=days_ago)


def _filing(form: str, period: str) -> dict:
    return {
        "ticker": "AAPL",
        "market": "US",
        "form": form,
        "fiscal_period": period,
        "filed_at": _filed_at(1),
        "url": f"https://www.sec.gov/example/AAPL-{form}-{period}",
        "accession": "0000000000-25-000001",
        "source": "SEC",
    }


def test_quarter_period_uses_report_date():
    filed = datetime(2025, 11, 1, tzinfo=timezone.utc)
    assert _period_for("10-Q", "2025-09-27", filed) == "2025-Q3"
    assert _period_for("10-Q", "2026-03-31", filed) == "2026-Q1"
    assert _period_for("10-Q", "", filed) == "2025-Q4"
    assert _period_for("10-K", "2025-09-27", filed) == "2025"
    assert _period_for("10-K", "", filed) == "2025"


def test_discover_us_includes_10q_and_skips_amendments(monkeypatch):
    async def fake_resolve(_ticker):
        return {"cik": "0000320193", "ticker": "AAPL"}

    async def fake_submissions(_cik):
        return {
            "filings": {
                "recent": {
                    "form": ["10-K", "10-Q", "10-Q", "10-K/A", "8-K", "20-F"],
                    "filingDate": [
                        "2025-11-01",
                        "2025-11-01",
                        "2025-11-01",
                        "2025-11-01",
                        "2025-11-01",
                        "2025-11-01",
                    ],
                    "reportDate": [
                        "2025-09-27",
                        "2025-09-27",
                        "2025-06-28",
                        "2025-09-27",
                        "2025-10-30",
                        "2025-09-30",
                    ],
                    "accessionNumber": [f"0000000000-25-00000{i}" for i in range(6)],
                    "primaryDocument": ["aapl-10k.htm"] * 6,
                }
            }
        }

    monkeypatch.setattr(filing_watcher_service, "resolve_ticker", fake_resolve)
    monkeypatch.setattr(filing_watcher_service, "get_submissions", fake_submissions)

    rows = run(filing_watcher_service.discover_us_filings("AAPL", days=500))
    assert [(row["form"], row["fiscal_period"]) for row in rows] == [
        ("10-K", "2025"),
        ("10-Q", "2025-Q3"),
        ("10-Q", "2025-Q2"),
        ("20-F", "2025"),
    ]
    assert all(row["url"].startswith("https://www.sec.gov/Archives/edgar/data/320193/") for row in rows)


def test_10q_notification_is_labelled_and_sent_once(tmp_path, monkeypatch):
    async def scenario():
        engine, Session = await _session_factory(tmp_path)
        async with Session() as session:
            _raw, user = await auth_service.request_magic_link(session, "quarterly@example.com")
            await watchlist_service.add_watchlist_item(
                session, user, "AAPL", company_name="Apple Inc."
            )
            assert await upsert_filing_event(session, _filing("10-K", "2025")) is not None
            assert await upsert_filing_event(session, _filing("10-Q", "2025-Q3")) is not None

            sent = []

            async def fake_report(_session, _ticker):
                return None

            def fake_send(to, subject, html, text=None, attachments=None):
                sent.append({"to": to, "subject": subject, "html": html, "text": text})
                return {"ok": True, "mode": "dryrun", "path": "/tmp/fake.eml"}

            monkeypatch.setattr(notification_service, "get_report_for_ticker", fake_report)
            monkeypatch.setattr(notification_service, "send_email", fake_send)

            first = await notification_service.process_notifications(session, days=30)
            assert first["emails"] == 2
            assert first["dryrun"] == 2
            subjects = " | ".join(item["subject"] for item in sent)
            assert "10-K annual report" in subjects
            assert "10-Q quarterly report" in subjects
            quarterly = next(item for item in sent if "10-Q" in item["subject"])
            assert "COMLB filing alert" in quarterly["html"]
            assert "annual filing alert" not in quarterly["html"].lower()
            assert "quarterly report" in quarterly["text"]

            second = await notification_service.process_notifications(session, days=30)
            assert second["emails"] == 0
            assert second["skipped"] == 2
            assert await session.scalar(select(func.count(Notification.id))) == 2
            assert await session.scalar(select(func.count(FilingEvent.id))) == 2
        await engine.dispose()

    run(scenario())
