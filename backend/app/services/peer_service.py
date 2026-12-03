"""Peer comparison sets for the one-page report.

Selection is intentionally conservative:

* same market first, then the same coarse industry group;
* ranked by revenue proximity (log distance), never by market cap alone unless
  revenue is unavailable for the subject;
* cross-market peers are only used when the local set has fewer than four
  usable companies, and every cross-market row is flagged;
* metrics come from the regular report builder, so a peer without statements is
  dropped instead of being guessed.

Peer lists and reports are cached for 24 hours because a single request can
otherwise trigger a dozen expensive EDGAR/AKShare reads.
"""
from __future__ import annotations

import asyncio
import logging
import math
import time
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional, Sequence, Tuple

from sqlalchemy import select

from app.database import AsyncSessionLocal
from app.models.db_models import Company
from app.services.exchange_rate_service import get_usd_exchange_rate
from app.services.peer_universe import (
    all_universe_by_ticker,
    group_from_industry,
    group_from_sic,
    universe_for,
)
from app.services.report_data_service import get_report_for_ticker

logger = logging.getLogger(__name__)

PEER_CACHE_TTL = 24 * 3600
REPORT_CACHE_TTL = 24 * 3600
INDUSTRY_CACHE_TTL = 7 * 24 * 3600
INDUSTRY_FAILURE_TTL = 10 * 60

_MIN_PEERS = 4
_MAX_PEERS = 8
_MAX_CANDIDATES = 10
_MAX_EXTRA = 3

_universe = all_universe_by_ticker()

_report_cache: Dict[str, Tuple[float, Optional[Dict[str, Any]]]] = {}
_peer_cache: Dict[Tuple[Any, ...], Tuple[float, Dict[str, Any]]] = {}
_industry_cache: Dict[str, Tuple[float, Optional[str]]] = {}


def clear_peer_cache() -> None:
    _report_cache.clear()
    _peer_cache.clear()
    _industry_cache.clear()


def _cache_lookup(cache, key, ttl):
    item = cache.get(key)
    if item is not None and time.time() - item[0] < ttl:
        return True, item[1]
    return False, None


def market_of(ticker: str) -> str:
    value = (ticker or "").upper()
    if value.endswith(".HK"):
        return "HK"
    if value.endswith(".SS") or value.endswith(".SZ"):
        return "CN"
    return "US"


def _universe_entry(ticker: str) -> Optional[Dict[str, str]]:
    return _universe.get((ticker or "").upper())


async def _load_report(session, ticker: str) -> Optional[Dict[str, Any]]:
    ticker = ticker.upper()
    hit, cached = _cache_lookup(_report_cache, ticker, REPORT_CACHE_TTL)
    if hit:
        return cached
    report = None
    try:
        if session is None:
            report = await get_report_for_ticker(None, ticker)
        else:
            async with AsyncSessionLocal() as own_session:
                report = await get_report_for_ticker(own_session, ticker)
    except Exception as exc:  # noqa: BLE001 - one bad peer must not break the set
        logger.warning("Peer report failed for %s: %s", ticker, exc)
        report = None
    _report_cache[ticker] = (time.time(), report)
    return report


def _lookup_asian_industry(ticker: str) -> Optional[str]:
    import akshare as ak

    ticker = ticker.upper()
    code = ticker.split(".")[0]
    try:
        if ticker.endswith(".HK"):
            frame = ak.stock_hk_company_profile_em(symbol=code.zfill(5))
            column = "所属行业"
        elif ticker.endswith(".SS") or ticker.endswith(".SZ"):
            frame = ak.stock_profile_cninfo(symbol=code)
            column = "所属行业"
        else:
            return None
        if frame is None or frame.empty or column not in frame.columns:
            return None
        value = frame.iloc[0].get(column)
        text = str(value).strip() if value is not None else ""
        return text or None
    except Exception:
        return None


async def _asian_industry(ticker: str) -> Optional[str]:
    ticker = ticker.upper()
    hit, cached = _cache_lookup(_industry_cache, ticker, INDUSTRY_CACHE_TTL)
    if hit:
        return cached
    industry = None
    try:
        industry = await asyncio.wait_for(asyncio.to_thread(_lookup_asian_industry, ticker), timeout=12)
    except Exception:
        industry = None
    ttl = INDUSTRY_CACHE_TTL if industry else INDUSTRY_FAILURE_TTL
    _industry_cache[ticker] = (time.time() - (INDUSTRY_CACHE_TTL - ttl), industry)
    return industry


async def _industry_info(session, ticker: str, report: Dict[str, Any], market: str) -> Dict[str, Any]:
    meta = report.get("meta") or {}
    sector = meta.get("sector") or "industrial"
    seed = _universe_entry(ticker) or {}

    if market == "US":
        sic = meta.get("sic")
        if not sic and session is not None:
            try:
                row = await session.scalar(select(Company).where(Company.ticker == ticker.upper()))
                sic = row.sic if row else None
            except Exception:
                sic = None
        group = group_from_sic(sic)
        if group:
            return {
                "key": f"sic:{group}",
                "label": f"SEC SIC {sic}",
                "source": "sec_sic",
                "group": group,
                "sic": sic,
            }
        bucket = "banks" if sector == "bank" else None
        return {
            "key": f"sector:{sector}",
            "label": f"sector bucket: {sector}",
            "source": "sector_bucket",
            "group": bucket,
            "sic": sic,
        }

    industry = await _asian_industry(ticker)
    source = "akshare" if industry else None
    if not industry and seed.get("industry"):
        industry = seed["industry"]
        source = "akshare_seed"
    group = seed.get("group") or group_from_industry(industry)
    if not group:
        group = "banks" if sector == "bank" else None
    if industry:
        return {
            "key": f"akshare:{industry}",
            "label": industry,
            "source": source or "akshare_seed",
            "group": group,
            "sic": None,
        }
    return {
        "key": f"sector:{sector}",
        "label": f"sector bucket: {sector}",
        "source": "sector_bucket",
        "group": group,
        "sic": None,
    }


def _classify_entry(entry: Dict[str, str], info: Dict[str, Any], market: str) -> Optional[str]:
    """Return ``exact`` for the same industry, ``broad`` for the same group."""
    group = info.get("group")
    if not group:
        if market == "US":
            if (info.get("key") or "").endswith(":bank"):
                return "broad" if entry.get("group") in ("banks", "insurance") else None
            return "broad" if entry.get("group") not in ("banks", "insurance") else None
        return "broad"

    if entry.get("group") != group:
        return None
    if market == "US":
        return "exact"

    industry_key = info.get("key") or ""
    if industry_key.startswith("akshare:"):
        subject_industry = industry_key.split(":", 1)[1]
        if entry.get("industry") == subject_industry:
            return "exact"
    return "broad"


async def _candidate_entries(
    session, market: str, info: Dict[str, Any], subject: str
) -> Tuple[List[Dict[str, str]], List[Dict[str, str]]]:
    exact: List[Dict[str, str]] = []
    broad: List[Dict[str, str]] = []
    seen = {subject}

    def add(item: Dict[str, str], match: str) -> None:
        ticker = item["ticker"].upper()
        if ticker in seen:
            return
        seen.add(ticker)
        entry = {**item, "ticker": ticker, "industry_match": match == "exact"}
        (exact if match == "exact" else broad).append(entry)

    if session is not None and market == "US":
        try:
            rows = (await session.execute(select(Company))).scalars().all()
        except Exception:
            rows = []
        for row in rows:
            ticker = (row.ticker or "").upper()
            if not ticker or ticker in seen:
                continue
            if group_from_sic(row.sic) != info.get("group"):
                continue
            add(
                {
                    "ticker": ticker,
                    "name": row.name or ticker,
                    "market": "US",
                    "group": info.get("group") or "",
                    "source": "database",
                },
                "exact",
            )

    for item in universe_for(market):
        ticker = item["ticker"].upper()
        if ticker in seen:
            continue
        match = _classify_entry(item, info, market)
        if match:
            add({**item, "source": "bundled_universe"}, match)

    return exact, broad


async def _cross_market_entries(
    session, market: str, info: Dict[str, Any], subject: str, existing: Sequence[str]
) -> List[Dict[str, str]]:
    group = info.get("group")
    if not group:
        return []
    seen = {subject, *[ticker.upper() for ticker in existing]}
    order = ["HK", "CN", "US"] if market != "US" else ["HK", "CN"]
    entries: List[Dict[str, str]] = []
    for candidate_market in order:
        if candidate_market == market:
            continue
        for item in universe_for(candidate_market):
            ticker = item["ticker"].upper()
            if ticker in seen or item.get("group") != group:
                continue
            seen.add(ticker)
            entries.append({**item, "source": "cross_market"})
    return entries


def _latest_index(years: Sequence[int], values: Sequence[Optional[float]]) -> Optional[Tuple[int, bool]]:
    pairs = [(index, year, value) for index, (year, value) in enumerate(zip(years, values)) if value is not None]
    if not pairs:
        return None
    index, year, value = pairs[-1]
    if len(pairs) >= 2:
        prev_index, prev_year, prev_value = pairs[-2]
        if year - prev_year == 1 and prev_value and prev_value > 0 and value < prev_value * 0.55:
            return prev_index, True
    return index, False


def _metrics_from_report(report: Dict[str, Any]) -> Dict[str, Any]:
    history = report.get("history") or {}
    years = history.get("fiscal_years") or []
    income = history.get("income") or {}
    financial = history.get("financial") or {}

    revenue_series = income.get("revenue") or []
    basis = "revenue"
    if not any(value is not None for value in revenue_series):
        revenue_series = financial.get("net_interest_income") or []
        basis = "net_interest_income"

    selected = _latest_index(years, revenue_series)
    revenue_local = None
    revenue_fy = None
    partial_period = False
    growth_pct = None
    if selected is not None:
        index, partial_period = selected
        revenue_local = revenue_series[index]
        revenue_fy = years[index] if index < len(years) else None
        previous = next(
            (
                revenue_series[j]
                for j in range(index - 1, -1, -1)
                if revenue_series[j] is not None and revenue_series[j] > 0
            ),
            None,
        )
        if revenue_local is not None and previous:
            growth_pct = round((revenue_local / previous - 1.0) * 100.0, 2)

    def value_at(series: Sequence[Optional[float]]):
        if selected is None or not series:
            return None
        index = selected[0]
        if index < len(series) and series[index] is not None:
            return series[index]
        for value in reversed(series):
            if value is not None:
                return value
        return None

    valuation = report.get("valuation") or {}
    target = valuation.get("target") or {}
    quote = report.get("quote") or {}
    pe = valuation.get("pe")
    if pe is not None and not (0.5 <= float(pe) <= 150):
        pe = None
    return {
        "revenue_local": revenue_local,
        "revenue_fy": revenue_fy,
        "revenue_basis": basis,
        "revenue_partial_period": partial_period,
        "revenue_growth_pct": growth_pct,
        "net_margin_pct": value_at(income.get("net_margin") or []),
        "roe_pct": value_at((history.get("ratios") or {}).get("roe") or []),
        "pe": pe,
        "rating": target.get("rating"),
        "rating_label": target.get("rating_label"),
        "market_cap_local": quote.get("market_cap"),
    }


async def _build_row(
    report: Dict[str, Any],
    ticker: str,
    market: str,
    *,
    is_subject: bool,
    cross_market: bool,
    reason: str,
    same_industry: bool = True,
) -> Optional[Dict[str, Any]]:
    if not report:
        return None
    metrics = _metrics_from_report(report)
    if metrics["revenue_local"] is None and metrics["market_cap_local"] is None:
        return None
    current_year = datetime.now(timezone.utc).year
    if metrics["revenue_fy"] is not None and current_year - int(metrics["revenue_fy"]) > 2:
        return None

    meta = report.get("meta") or {}
    trading_currency = (meta.get("trading_currency") or "").upper()
    reporting_currency = (meta.get("reporting_currency") or trading_currency).upper()
    fx_to_trading = meta.get("fx_to_trading")
    quote_as_of = meta.get("quote_as_of") or meta.get("as_of") or ""
    date_str = str(quote_as_of)[:10]

    usd_rate = None
    if trading_currency:
        for attempt in (date_str, datetime.now(timezone.utc).strftime("%Y-%m-%d")):
            if not attempt:
                continue
            try:
                usd_rate = await get_usd_exchange_rate(attempt, trading_currency)
            except Exception:
                usd_rate = None
            if usd_rate is not None:
                break

    revenue_usd = None
    if metrics["revenue_local"] is not None and usd_rate is not None:
        if reporting_currency == trading_currency or fx_to_trading == 1.0:
            revenue_local_in_trading = metrics["revenue_local"]
        elif fx_to_trading:
            revenue_local_in_trading = metrics["revenue_local"] * float(fx_to_trading)
        else:
            revenue_local_in_trading = None
        if revenue_local_in_trading is not None:
            revenue_usd = round(revenue_local_in_trading * usd_rate, 2)

    market_cap_usd = None
    if metrics["market_cap_local"] is not None and usd_rate is not None:
        market_cap_usd = round(metrics["market_cap_local"] * usd_rate / 1_000_000, 2)

    name = meta.get("name") or (_universe_entry(ticker) or {}).get("name") or ticker
    return {
        "ticker": ticker.upper(),
        "name": name,
        "market": market,
        "is_subject": is_subject,
        "cross_market": cross_market,
        "same_industry": same_industry,
        "selection_reason": reason,
        "currency": "USD",
        "units": "USD millions",
        "market_cap": market_cap_usd,
        "market_cap_local": metrics["market_cap_local"],
        "local_currency": trading_currency or None,
        "revenue": revenue_usd,
        "revenue_local": metrics["revenue_local"],
        "revenue_fy": metrics["revenue_fy"],
        "revenue_basis": metrics["revenue_basis"],
        "revenue_partial_period": metrics["revenue_partial_period"],
        "revenue_growth_pct": metrics["revenue_growth_pct"],
        "net_margin_pct": metrics["net_margin_pct"],
        "roe_pct": metrics["roe_pct"],
        "pe": metrics["pe"],
        "rating": metrics["rating"],
        "rating_label": metrics["rating_label"],
        "report_url": f"/company/{ticker.upper()}/report",
    }


def _proximity(subject: Dict[str, Any], row: Dict[str, Any]) -> float:
    subject_rev = subject.get("revenue")
    row_rev = row.get("revenue")
    if subject_rev and subject_rev > 0 and row_rev and row_rev > 0:
        return abs(math.log(row_rev) - math.log(subject_rev))
    subject_cap = subject.get("market_cap")
    row_cap = row.get("market_cap")
    if subject_cap and subject_cap > 0 and row_cap and row_cap > 0:
        return abs(math.log(row_cap) - math.log(subject_cap))
    if subject.get("local_currency") == row.get("local_currency"):
        subject_local = subject.get("revenue_local") or subject.get("market_cap_local")
        row_local = row.get("revenue_local") or row.get("market_cap_local")
        if subject_local and subject_local > 0 and row_local and row_local > 0:
            return abs(math.log(row_local) - math.log(subject_local))
    return 1e9


async def _fetch_rows(session, entries: Sequence[Dict[str, str]], limit: int) -> List[Dict[str, Any]]:
    semaphore = asyncio.Semaphore(3)

    async def one(entry: Dict[str, str]):
        async with semaphore:
            report = await _load_report(session, entry["ticker"])
            if report is None:
                return None
            market = entry.get("market") or market_of(entry["ticker"])
            return await _build_row(
                report,
                entry["ticker"],
                market,
                is_subject=False,
                cross_market=entry.get("source") == "cross_market",
                reason="revenue proximity",
                same_industry=bool(entry.get("industry_match", True)),
            )

    results = await asyncio.gather(*(one(entry) for entry in list(entries)[: max(limit, _MAX_CANDIDATES)]))
    return [row for row in results if row is not None]


def _parse_extra(extra: Optional[str]) -> List[str]:
    if not extra:
        return []
    items = []
    for part in extra.split(","):
        ticker = part.strip().upper()
        if ticker and ticker not in items:
            items.append(ticker)
    return items[:_MAX_EXTRA]


async def get_peers(
    session,
    ticker: str,
    limit: int = 6,
    extra: Optional[str] = None,
) -> Optional[Dict[str, Any]]:
    """Return the comparison set for ``ticker`` or None when it has no report."""
    ticker = ticker.upper()
    market = market_of(ticker)
    limit = max(_MIN_PEERS, min(_MAX_PEERS, int(limit or 6)))
    extras = _parse_extra(extra)
    cache_key = (ticker, limit, tuple(extras))
    hit, cached = _cache_lookup(_peer_cache, cache_key, PEER_CACHE_TTL)
    if hit:
        return cached

    subject_report = await _load_report(session, ticker)
    if subject_report is None:
        return None

    subject = await _build_row(
        subject_report,
        ticker,
        market,
        is_subject=True,
        cross_market=False,
        reason="subject",
    )
    if subject is None:
        return None

    info = await _industry_info(session, ticker, subject_report, market)
    exact_entries, broad_entries = await _candidate_entries(session, market, info, ticker)
    candidate_count = min(len(exact_entries), _MAX_CANDIDATES)
    peers = await _fetch_rows(session, exact_entries, limit)
    peers = [row for row in peers if row["ticker"] != ticker]
    peers.sort(key=lambda row: _proximity(subject, row))
    peers = peers[:limit]

    if len(peers) < _MIN_PEERS and broad_entries:
        candidate_count += min(len(broad_entries), _MAX_CANDIDATES)
        broad_rows = await _fetch_rows(session, broad_entries, limit)
        seen_peers = {row["ticker"] for row in peers}
        broad_rows = [row for row in broad_rows if row["ticker"] not in seen_peers]
        broad_rows.sort(key=lambda row: _proximity(subject, row))
        for row in broad_rows:
            if len(peers) >= limit:
                break
            peers.append(row)
        peers.sort(key=lambda row: _proximity(subject, row))

    cross_market_used = False
    notes: List[str] = []
    if len(peers) < _MIN_PEERS:
        existing = [row["ticker"] for row in peers]
        cross_entries = await _cross_market_entries(session, market, info, ticker, existing)
        if cross_entries:
            candidate_count += min(len(cross_entries), _MAX_CANDIDATES)
            cross_rows = await _fetch_rows(session, cross_entries, limit)
            cross_rows.sort(key=lambda row: _proximity(subject, row))
            for row in cross_rows:
                if row["ticker"] in {peer["ticker"] for peer in peers}:
                    continue
                if len(peers) >= limit:
                    break
                row["cross_market"] = True
                row["selection_reason"] = "cross-market revenue proximity"
                peers.append(row)
                cross_market_used = True
            if cross_market_used:
                notes.append(
                    "The local market had fewer than four usable peers; cross-market companies are marked."
                )
        if len(peers) < _MIN_PEERS:
            notes.append(
                f"Only {len(peers)} peer(s) had usable statements; missing values are left empty."
            )

    seen = {ticker, *(row["ticker"] for row in peers)}
    for extra_ticker in extras:
        if extra_ticker in seen:
            continue
        extra_report = await _load_report(session, extra_ticker)
        if extra_report is None:
            notes.append(f"{extra_ticker} was added for this view but has no usable statements.")
            continue
        row = await _build_row(
            extra_report,
            extra_ticker,
            market_of(extra_ticker),
            is_subject=False,
            cross_market=market_of(extra_ticker) != market,
            reason="user-added",
        )
        if row is None:
            notes.append(f"{extra_ticker} was added for this view but has no usable statements.")
            continue
        peers.append(row)
        seen.add(extra_ticker)

    payload = {
        "subject": subject,
        "peers": peers,
        "selection": {
            "industry_key": info["key"],
            "industry_label": info["label"],
            "industry_source": info["source"],
            "sic": info["sic"],
            "subject_market": market,
            "cross_market_used": cross_market_used,
            "peer_count": len(peers),
            "limit": limit,
            "candidate_count": candidate_count,
            "ranking": "revenue proximity (log-distance)",
            "notes": notes,
            "as_of": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        },
    }
    _peer_cache[cache_key] = (time.time(), payload)
    return payload
