"""Live market data for the 1-page report.

Yahoo Finance (via yfinance) is used only for quote-level data: price, market cap,
shares outstanding, dividend history and the business summary. Statement data keeps
coming from SEC EDGAR / AKShare.

All lookups are best-effort: a failure returns a dict with ``ok=False`` and an
``error`` string instead of raising, so the report endpoint can degrade to
``partial: true``.
"""
from __future__ import annotations

import threading
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from typing import Any, Dict, Optional

_QUOTE_TTL = 15 * 60
_DIVIDEND_TTL = 60 * 60

_quote_cache: Dict[str, tuple] = {}
_dividend_cache: Dict[str, tuple] = {}
_cache_lock = threading.Lock()

_pool = ThreadPoolExecutor(max_workers=4, thread_name_prefix="mktdata")


def _yahoo_symbol(ticker: str) -> str:
    """Normalize HK/CN tickers to the Yahoo format; US tickers pass through."""
    t = ticker.strip().upper()
    if t.endswith((".HK", ".SS", ".SZ")):
        if t.endswith(".HK"):
            code = t[:-3]
            if code.isdigit():
                return f"{int(code):04d}.HK"
        return t
    if t.isdigit():
        if len(t) == 5:
            return f"{int(t):04d}.HK"
        if len(t) == 6:
            return f"{t}.SS" if t.startswith("6") else f"{t}.SZ"
    return t


def _with_timeout(fn, timeout: float):
    future = _pool.submit(fn)
    try:
        return future.result(timeout=timeout)
    except Exception:
        return None


def _cache_get(cache: Dict[str, tuple], key: str, ttl: int):
    with _cache_lock:
        item = cache.get(key)
        if item and time.time() - item[0] < ttl:
            return item[1]
    return None


def _cache_set(cache: Dict[str, tuple], key: str, value):
    with _cache_lock:
        cache[key] = (time.time(), value)


def _pct(value: Any) -> Optional[float]:
    """Normalize a yield that may be a fraction (0.0042) or a percent (0.42)."""
    try:
        v = float(value)
    except (TypeError, ValueError):
        return None
    if v > 1:
        v = v / 100.0
    return v if v >= 0 else None


def _num(value: Any) -> Optional[float]:
    try:
        v = float(value)
    except (TypeError, ValueError):
        return None
    if v != v:  # NaN
        return None
    return v


def _fetch_quote(ticker: str) -> Dict[str, Any]:
    symbol = _yahoo_symbol(ticker)
    result: Dict[str, Any] = {
        "ok": False,
        "error": None,
        "price": None,
        "previous_close": None,
        "market_cap": None,
        "shares_outstanding": None,
        "trailing_pe": None,
        "trailing_eps": None,
        "dividend_rate": None,
        "dividend_yield": None,
        "beta": None,
        "week52_high": None,
        "week52_low": None,
        "trading_currency": None,
        "reporting_currency": None,
        "name": None,
        "business_summary": None,
        "sector": None,
        "industry": None,
        "website": None,
        "employees": None,
        "book_value_per_share": None,
        "price_to_book": None,
        "as_of": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "source": "Yahoo Finance (yfinance)",
    }

    try:
        import yfinance as yf

        stock = yf.Ticker(symbol)
        info = stock.info or {}
        if not info:
            raise RuntimeError("empty quote response")
        fast = getattr(stock, "fast_info", None)

        price = _num(info.get("currentPrice")) or _num(info.get("regularMarketPrice"))
        if price is None and fast is not None:
            try:
                price = _num(fast.last_price)
            except Exception:
                price = None
        previous = _num(info.get("previousClose")) or _num(info.get("regularMarketPreviousClose"))
        if previous is None and fast is not None:
            try:
                previous = _num(fast.previous_close)
            except Exception:
                previous = None

        shares = _num(info.get("sharesOutstanding"))
        if shares is None and fast is not None:
            try:
                shares = _num(fast.shares)
            except Exception:
                shares = None

        market_cap = _num(info.get("marketCap"))
        if market_cap is None and price is not None and shares:
            market_cap = price * shares

        result.update(
            {
                "ok": price is not None or market_cap is not None,
                "price": price,
                "previous_close": previous,
                "market_cap": market_cap,
                "shares_outstanding": shares,
                "trailing_pe": _num(info.get("trailingPE")),
                "trailing_eps": _num(info.get("trailingEps")),
                "dividend_rate": _num(info.get("dividendRate"))
                or _num(info.get("trailingAnnualDividendRate")),
                "dividend_yield": _pct(info.get("dividendYield")),
                "beta": _num(info.get("beta")),
                "week52_high": _num(info.get("fiftyTwoWeekHigh")),
                "week52_low": _num(info.get("fiftyTwoWeekLow")),
                "trading_currency": info.get("currency"),
                "reporting_currency": info.get("financialCurrency"),
                "name": info.get("longName") or info.get("shortName"),
                "business_summary": info.get("longBusinessSummary"),
                "sector": info.get("sector"),
                "industry": info.get("industry"),
                "website": info.get("website"),
                "employees": info.get("fullTimeEmployees"),
                "book_value_per_share": _num(info.get("bookValue")),
                "price_to_book": _num(info.get("priceToBook")),
                "country": info.get("country"),
                "exchange": info.get("fullExchangeName") or info.get("exchange"),
            }
        )
        if result["dividend_yield"] is None and result["dividend_rate"] and price:
            result["dividend_yield"] = result["dividend_rate"] / price
    except Exception as exc:  # noqa: BLE001 - network/library errors are expected
        result["error"] = f"{type(exc).__name__}: {exc}"
    return result


def get_quote(ticker: str, timeout: float = 20.0) -> Dict[str, Any]:
    """Return a cached quote dict. Never raises."""
    symbol = _yahoo_symbol(ticker)
    cached = _cache_get(_quote_cache, symbol, _QUOTE_TTL)
    if cached is not None:
        return cached
    data = _with_timeout(lambda: _fetch_quote(symbol), timeout)
    if data is None:
        data = {
            "ok": False,
            "error": "quote lookup timed out",
            "price": None,
            "market_cap": None,
            "shares_outstanding": None,
            "as_of": datetime.now(timezone.utc).isoformat(timespec="seconds"),
            "source": "Yahoo Finance (yfinance)",
        }
    _cache_set(_quote_cache, symbol, data)
    return data


def _fetch_dividends(ticker: str) -> Dict[int, float]:
    import yfinance as yf

    stock = yf.Ticker(_yahoo_symbol(ticker))
    series = stock.dividends
    out: Dict[int, float] = {}
    if series is None or len(series) == 0:
        return out
    for stamp, value in series.items():
        try:
            year = int(stamp.year)
            amount = float(value)
        except Exception:
            continue
        if amount > 0:
            out[year] = round(out.get(year, 0.0) + amount, 6)
    return out


def get_dividends_by_year(ticker: str, timeout: float = 20.0) -> Dict[int, float]:
    """Cash dividends per share aggregated by calendar year (trading currency)."""
    symbol = _yahoo_symbol(ticker)
    cached = _cache_get(_dividend_cache, symbol, _DIVIDEND_TTL)
    if cached is not None:
        return cached
    data = _with_timeout(lambda: _fetch_dividends(symbol), timeout) or {}
    _cache_set(_dividend_cache, symbol, data)
    return data
