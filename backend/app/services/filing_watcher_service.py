"""Discover new filings for watchlisted companies.

Sources:
- US: SEC submissions JSON (10-K / 20-F annual, 10-Q quarterly)
- HK: HKEXnews "Annual Results" title search
- CN: CNINFO annual-report category

The watcher is deliberately conservative: every source request is spaced out and
FilingEvent rows are unique per market/ticker/form/fiscal period.
"""
from __future__ import annotations

import asyncio
import json
import logging
import re
from datetime import datetime, timedelta, timezone
from typing import Any, Dict, List, Optional

import httpx
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import settings
from app.models.db_models import FilingEvent, WatchlistItem
from app.services.sec_client import get_submissions, resolve_ticker
from app.services.watchlist_service import market_for_ticker

logger = logging.getLogger(__name__)

HKEX_BASE = "https://www1.hkexnews.hk"
CNINFO_BASE = "https://www.cninfo.com.cn"
CNINFO_STATIC = "https://static.cninfo.com.cn"

BROWSER_HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 "
        "(KHTML, like Gecko) Chrome/120.0 Safari/537.36"
    ),
    "Accept-Language": "en-US,en;q=0.8,zh-CN;q=0.6",
}

_YEAR_RE = re.compile(r"(?:19|20)\d{2}")
_YEAR_ENDED_RE = re.compile(
    r"(?:YEAR|PERIOD)\s+ENDED[^\d]{0,40}((?:19|20)\d{2})", re.IGNORECASE
)
US_FORMS = ("10-K", "20-F", "10-Q")


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


def _parse_date(value: Optional[str]) -> Optional[datetime]:
    if not value:
        return None
    for fmt in ("%Y-%m-%d", "%Y-%m-%d %H:%M:%S", "%d/%m/%Y %H:%M:%S", "%d/%m/%Y %H:%M", "%d/%m/%Y"):
        try:
            return datetime.strptime(str(value).strip(), fmt).replace(tzinfo=timezone.utc)
        except ValueError:
            continue
    return None


def _fiscal_year(text: str, fallback: int) -> str:
    match = _YEAR_ENDED_RE.search(text or "")
    if match:
        return match.group(1)
    years = _YEAR_RE.findall(text or "")
    if years:
        return years[-1]
    return str(fallback)


def _period_for(form: str, report_date: str, filed_at: datetime) -> str:
    if form == "10-Q":
        period_end = _parse_date(str(report_date)[:10]) or filed_at
        quarter = (period_end.month - 1) // 3 + 1
        return f"{period_end.year}-Q{quarter}"
    return str(report_date)[:4] or str(filed_at.year)


def _dedupe_by_period(rows: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    seen = set()
    result = []
    for row in rows:
        key = (row.get("form"), row.get("fiscal_period"))
        if key in seen:
            continue
        seen.add(key)
        result.append(row)
    return result


# --------------------------------------------------------------------------- #
# US — SEC submissions
# --------------------------------------------------------------------------- #
async def discover_us_filings(ticker: str, days: int) -> List[Dict[str, Any]]:
    cutoff = utcnow() - timedelta(days=days)
    info = await resolve_ticker(ticker)
    if not info:
        return []
    await asyncio.sleep(0.2)

    submissions = await get_submissions(info["cik"])
    recent = (submissions.get("filings") or {}).get("recent") or {}
    forms = recent.get("form") or []
    filing_dates = recent.get("filingDate") or []
    report_dates = recent.get("reportDate") or []
    accessions = recent.get("accessionNumber") or []
    primary_docs = recent.get("primaryDocument") or []
    cik = str(info["cik"]).lstrip("0") or "0"

    filings: List[Dict[str, Any]] = []
    for index, form in enumerate(forms):
        if form not in US_FORMS:
            continue
        filed_at = _parse_date(filing_dates[index] if index < len(filing_dates) else None)
        if filed_at is None or filed_at < cutoff:
            continue

        accession = accessions[index] if index < len(accessions) else ""
        document = primary_docs[index] if index < len(primary_docs) else ""
        report_date = report_dates[index] if index < len(report_dates) else ""
        fiscal_period = _period_for(form, report_date, filed_at)

        if document:
            url = (
                f"https://www.sec.gov/Archives/edgar/data/{cik}/"
                f"{accession.replace('-', '')}/{document}"
            )
        else:
            url = (
                f"https://www.sec.gov/Archives/edgar/data/{cik}/"
                f"{accession.replace('-', '')}/{accession}-index.htm"
            )

        filings.append(
            {
                "ticker": ticker.upper(),
                "market": "US",
                "form": form,
                "fiscal_period": fiscal_period,
                "filed_at": filed_at,
                "url": url,
                "accession": accession,
                "source": "SEC",
            }
        )

    return _dedupe_by_period(filings)


# --------------------------------------------------------------------------- #
# HK — HKEXnews
# --------------------------------------------------------------------------- #
async def _hkex_stock_id(client: httpx.AsyncClient, code: str) -> Optional[int]:
    response = await client.get(
        f"{HKEX_BASE}/search/prefix.do",
        params={
            "callback": "callback",
            "lang": "EN",
            "type": "A",
            "name": code,
            "market": "SEHK",
        },
    )
    response.raise_for_status()
    match = re.search(r"\{.*\}", response.text, re.S)
    if not match:
        return None
    data = json.loads(match.group(0))
    wanted = code.lstrip("0")
    for item in data.get("stockInfo") or []:
        if str(item.get("code", "")).lstrip("0") == wanted:
            return item.get("stockId")
    return None


async def discover_hk_filings(ticker: str, days: int) -> List[Dict[str, Any]]:
    cutoff = utcnow() - timedelta(days=days)
    code = ticker.split(".")[0].zfill(5)
    end = utcnow()
    start = end - timedelta(days=min(days, 365))

    async with httpx.AsyncClient(
        headers=BROWSER_HEADERS, timeout=45.0, follow_redirects=True
    ) as client:
        stock_id = await _hkex_stock_id(client, code)
        if stock_id is None:
            return []
        await asyncio.sleep(0.3)

        response = await client.get(
            f"{HKEX_BASE}/search/titleSearchServlet.do",
            params={
                "sortDir": 0,
                "sortByOptions": "DateTime",
                "category": 0,
                "market": "SEHK",
                "stockId": stock_id,
                "documentType": -1,
                "fromDate": start.strftime("%Y%m%d"),
                "toDate": end.strftime("%Y%m%d"),
                "title": "ANNUAL RESULTS",
                "searchType": 1,
                "t1code": -2,
                "t2Gcode": -2,
                "t2code": -2,
                "rowRange": 100,
                "lang": "en",
            },
        )
        response.raise_for_status()
        payload = response.json()

    raw_rows = payload.get("result") or "[]"
    rows = json.loads(raw_rows) if isinstance(raw_rows, str) else raw_rows
    filings: List[Dict[str, Any]] = []
    for row in rows:
        title = row.get("TITLE") or ""
        if "ANNUAL RESULTS" not in title.upper():
            continue
        filed_at = _parse_date(row.get("DATE_TIME"))
        if filed_at is None or filed_at < cutoff:
            continue
        link = row.get("FILE_LINK") or ""
        if not link:
            continue
        filings.append(
            {
                "ticker": ticker.upper(),
                "market": "HK",
                "form": "ANNUAL RESULTS",
                "fiscal_period": _fiscal_year(title, filed_at.year - 1),
                "filed_at": filed_at,
                "url": f"{HKEX_BASE}{link}",
                "accession": str(row.get("NEWS_ID") or ""),
                "source": "HKEX",
            }
        )
    return _dedupe_by_period(filings)


# --------------------------------------------------------------------------- #
# CN — CNINFO
# --------------------------------------------------------------------------- #
_ORG_CACHE: Dict[str, str] = {}


def _cninfo_column(code: str) -> str:
    if code.startswith("6"):
        return "sse"
    if code.startswith(("0", "3")):
        return "szse"
    return "bj"


async def _cninfo_org_id(client: httpx.AsyncClient, code: str) -> Optional[str]:
    if code in _ORG_CACHE:
        return _ORG_CACHE[code]
    response = await client.post(
        f"{CNINFO_BASE}/new/information/topSearch/query",
        data={"keyWord": code, "maxNum": 10},
    )
    response.raise_for_status()
    for item in response.json() or []:
        if str(item.get("code")) == code:
            org_id = item.get("orgId")
            if org_id:
                _ORG_CACHE[code] = org_id
                return org_id
    return None


async def discover_cn_filings(ticker: str, days: int) -> List[Dict[str, Any]]:
    cutoff = utcnow() - timedelta(days=days)
    code = ticker.split(".")[0].zfill(6)
    end = utcnow()
    start = end - timedelta(days=min(days, 365))

    async with httpx.AsyncClient(
        headers=BROWSER_HEADERS, timeout=45.0, follow_redirects=True
    ) as client:
        org_id = await _cninfo_org_id(client, code)
        if org_id is None:
            return []
        await asyncio.sleep(0.3)

        response = await client.post(
            f"{CNINFO_BASE}/new/hisAnnouncement/query",
            data={
                "pageNum": 1,
                "pageSize": 50,
                "column": _cninfo_column(code),
                "tabName": "fulltext",
                "plate": "",
                "stock": f"{code},{org_id}",
                "searchkey": "",
                "seDate": f"{start.strftime('%Y-%m-%d')}~{end.strftime('%Y-%m-%d')}",
                "type": "",
                "isHLtitle": "true",
                "category": "category_ndbg_szsh",
            },
        )
        response.raise_for_status()
        payload = response.json()

    filings: List[Dict[str, Any]] = []
    for row in payload.get("announcements") or []:
        title = row.get("announcementTitle") or ""
        if "年度报告" not in title:
            continue
        if any(marker in title for marker in ("摘要", "英文", "半年度", "季度", "已取消")):
            continue
        stamp = row.get("announcementTime")
        filed_at = (
            datetime.fromtimestamp(stamp / 1000, tz=timezone.utc)
            if isinstance(stamp, (int, float))
            else None
        )
        if filed_at is None or filed_at < cutoff:
            continue
        adjunct = row.get("adjunctUrl") or ""
        if not adjunct:
            continue
        filings.append(
            {
                "ticker": ticker.upper(),
                "market": "CN",
                "form": "ANNUAL REPORT",
                "fiscal_period": _fiscal_year(title, filed_at.year - 1),
                "filed_at": filed_at,
                "url": f"{CNINFO_STATIC}/{adjunct.lstrip('/')}",
                "accession": str(row.get("announcementId") or ""),
                "source": "CNINFO",
            }
        )
    return _dedupe_by_period(filings)


async def discover_filings_for_item(ticker: str, market: str, days: int) -> List[Dict[str, Any]]:
    market = (market or market_for_ticker(ticker)).upper()
    if market == "HK":
        return await discover_hk_filings(ticker, days)
    if market == "CN":
        return await discover_cn_filings(ticker, days)
    return await discover_us_filings(ticker, days)


# --------------------------------------------------------------------------- #
# Persistence
# --------------------------------------------------------------------------- #
async def upsert_filing_event(
    session: AsyncSession, filing: Dict[str, Any]
) -> Optional[FilingEvent]:
    """Insert one filing, returning None when it is already known."""
    existing = await session.scalar(
        select(FilingEvent.id).where(
            FilingEvent.market == filing["market"],
            FilingEvent.ticker == filing["ticker"],
            FilingEvent.form == filing["form"],
            FilingEvent.fiscal_period == filing["fiscal_period"],
        )
    )
    if existing is not None:
        return None

    row = FilingEvent(
        ticker=filing["ticker"],
        market=filing["market"],
        form=filing["form"],
        fiscal_period=filing["fiscal_period"],
        filed_at=filing["filed_at"],
        url=filing.get("url"),
        accession=filing.get("accession"),
        source=filing.get("source"),
    )
    try:
        async with session.begin_nested():
            session.add(row)
            await session.flush()
    except IntegrityError:
        logger.info(
            "Filing already recorded: %s %s %s",
            filing["ticker"], filing["form"], filing["fiscal_period"],
        )
        return None
    await session.commit()
    return row


async def watch_all(session: AsyncSession, days: Optional[int] = None) -> List[FilingEvent]:
    """Poll every distinct watchlisted ticker and persist newly seen filings."""
    lookback = days or settings.watcher_lookback_days
    pairs = (
        await session.execute(
            select(WatchlistItem.ticker, WatchlistItem.market).distinct()
        )
    ).all()

    new_events: List[FilingEvent] = []
    for ticker, market in pairs:
        try:
            filings = await discover_filings_for_item(ticker, market, lookback)
        except Exception as exc:  # noqa: BLE001 - one bad source must not stop the run
            logger.warning("Filing lookup failed for %s: %s", ticker, exc)
            continue

        for filing in filings:
            event = await upsert_filing_event(session, filing)
            if event is not None:
                new_events.append(event)
                logger.info(
                    "New annual filing: %s %s %s (%s)",
                    filing["ticker"], filing["form"],
                    filing["fiscal_period"], filing["source"],
                )
        await asyncio.sleep(0.5)
    return new_events
