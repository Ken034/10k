"""Assemble report payloads from statement caches plus a live quote."""
from __future__ import annotations

import asyncio
from datetime import datetime, timezone
from typing import Any, Dict, Optional

from sqlalchemy.ext.asyncio import AsyncSession

from app.services.asian_stock_service import fetch_asian_stock, is_asian_ticker
from app.services.company_service import get_company_report_inputs
from app.services.exchange_rate_service import get_usd_exchange_rate
from app.services.market_data_service import get_quote
from app.services.report_service import (
    build_asia_report,
    build_us_report,
    fiscal_years_from_metrics,
    series_from_metrics,
)


def _valid_currency(code: Optional[str]) -> Optional[str]:
    if not code:
        return None
    code = str(code).strip().upper()
    return code if len(code) == 3 and code.isalpha() else None


async def fx_to_trading(
    reporting: Optional[str], trading: Optional[str], as_of: Optional[str]
) -> Optional[float]:
    """Units of trading currency per 1 unit of reporting currency."""
    reporting = _valid_currency(reporting)
    trading = _valid_currency(trading)
    if not reporting or not trading:
        return None
    if reporting == trading:
        return 1.0
    date_str = (as_of or datetime.now(timezone.utc).isoformat())[:10]
    rep_usd, trade_usd = await asyncio.gather(
        get_usd_exchange_rate(date_str, reporting),
        get_usd_exchange_rate(date_str, trading),
    )
    if rep_usd and trade_usd:
        return rep_usd / trade_usd
    return None


async def get_report_for_ticker(session: AsyncSession, ticker: str) -> Optional[Dict[str, Any]]:
    """Return a report payload, or None when no statements exist for the ticker."""
    loop = asyncio.get_event_loop()

    if is_asian_ticker(ticker):
        data = await loop.run_in_executor(None, fetch_asian_stock, ticker, 10)
        if not data:
            return None
        quote = await loop.run_in_executor(None, get_quote, ticker)
        profile = data.get("profile") or {}
        trading = profile.get("currency") or quote.get("trading_currency")
        reporting = data.get("reporting_currency") or quote.get("reporting_currency") or trading
        # Cached HK rows written before the currency fix default to HKD. Yahoo's
        # financialCurrency still identifies mainland issuers that file in CNY,
        # and Eastmoney never converts CNY statements, so trust that signal.
        if (
            _valid_currency(reporting) == "HKD"
            and _valid_currency(quote.get("reporting_currency")) == "CNY"
        ):
            reporting = "CNY"
            data["reporting_currency"] = "CNY"
        fx = await fx_to_trading(reporting, trading, quote.get("as_of"))
        return build_asia_report(ticker=ticker, data=data, quote=quote, fx_to_trading=fx)

    inputs = await get_company_report_inputs(session, ticker)
    if inputs is None:
        return None
    company, metrics_map = inputs
    years = fiscal_years_from_metrics(metrics_map)
    series = series_from_metrics(metrics_map, years)
    has_statements = any(
        value is not None
        for key in ("revenue", "net_income", "total_assets", "net_interest_income")
        for value in series.get(key, [])
    )
    if not has_statements:
        return None

    quote = await loop.run_in_executor(None, get_quote, ticker)
    trading = quote.get("trading_currency") or "USD"
    # SEC series are extracted in USD (local-currency facts are converted), so
    # Yahoo's financialCurrency (e.g. CNY for BABA, EUR for RACE) mislabels them.
    reporting = "USD"
    fx = await fx_to_trading(reporting, trading, quote.get("as_of"))
    return build_us_report(
        ticker=ticker,
        name=company.name,
        exchange=(quote.get("exchange") or "US"),
        sector_bucket=company.sector_bucket or "regular",
        metrics_map=metrics_map,
        quote=quote,
        trading_currency=trading,
        reporting_currency=reporting,
        fx_to_trading=fx,
        sic=company.sic,
    )
