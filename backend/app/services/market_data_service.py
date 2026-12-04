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
_QUOTE_FAILURE_TTL = 60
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


def _pct(value: Any, cross_check: Optional[float] = None) -> Optional[float]:
    """Normalize a provider yield of unknown scale to a fraction (0.0042 = 0.42%).

    Providers are inconsistent: yfinance ``dividendYield`` arrives as a percent
    (0.31 = 0.31%) while ``trailingAnnualDividendYield`` and our own
    rate/price fallback arrive as fractions. Scale cannot be inferred from
    magnitude alone, so when ``cross_check`` (dividend_rate / price, an
    unambiguous fraction) is available it decides the unit.
    """
    try:
        v = float(value)
    except (TypeError, ValueError):
        return None
    if v != v or v < 0:
        return None
    if cross_check and cross_check > 0:
        tol = max(0.0025, 0.25 * cross_check)
        if abs(v - cross_check) <= tol:
            return v
        if abs(v / 100.0 - cross_check) <= tol:
            return v / 100.0
        return v / 100.0 if v > 1 else v
    return v / 100.0 if v > 1 else v


def _num(value: Any) -> Optional[float]:
    try:
        v = float(value)
    except (TypeError, ValueError):
        return None
    if v != v:  # NaN
        return None
    return v


def _history_snapshot(stock: Any) -> Dict[str, Any]:
    """Fallback quote fields from daily prices when the info payload is partial."""
    out: Dict[str, Any] = {}
    try:
        hist = stock.history(period="1y", auto_adjust=False)
    except Exception:
        return out
    if hist is None or len(hist) == 0 or "Close" not in hist:
        return out
    closes = hist["Close"].dropna()
    if len(closes) == 0:
        return out
    try:
        out["price"] = float(closes.iloc[-1])
        if len(closes) >= 2:
            out["previous_close"] = float(closes.iloc[-2])
        out["week52_high"] = float(closes.max())
        out["week52_low"] = float(closes.min())
    except Exception:
        pass
    try:
        meta = stock.history_metadata or {}
        out["trading_currency"] = meta.get("currency")
    except Exception:
        pass
    return out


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
        try:
            info = stock.info or {}
        except Exception:
            info = {}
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

        rate = _num(info.get("dividendRate")) or _num(info.get("trailingAnnualDividendRate"))
        cross_check = rate / price if rate and price else None
        dy = _pct(info.get("dividendYield"), cross_check)
        if dy is None:
            dy = _pct(info.get("trailingAnnualDividendYield"), cross_check)

        history: Dict[str, Any] = {}
        if price is None or not info.get("fiftyTwoWeekHigh") or not info.get("currency"):
            history = _history_snapshot(stock)
            if price is None:
                price = _num(history.get("price"))
            if previous is None:
                previous = _num(history.get("previous_close"))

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
                "dividend_rate": rate,
                "dividend_yield": dy,
                "beta": _num(info.get("beta")),
                "week52_high": _num(info.get("fiftyTwoWeekHigh"))
                or _num(history.get("week52_high")),
                "week52_low": _num(info.get("fiftyTwoWeekLow"))
                or _num(history.get("week52_low")),
                "trading_currency": info.get("currency") or history.get("trading_currency"),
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
        if not result["ok"]:
            result["error"] = "empty quote response" if not info else "no price data"
    except Exception as exc:  # noqa: BLE001 - network/library errors are expected
        result["error"] = f"{type(exc).__name__}: {exc}"
    return result


def get_quote(ticker: str, timeout: float = 20.0) -> Dict[str, Any]:
    """Return a cached quote dict. Never raises."""
    symbol = _yahoo_symbol(ticker)
    with _cache_lock:
        item = _quote_cache.get(symbol)
    if item is not None:
        age = time.time() - item[0]
        ttl = _QUOTE_TTL if item[1].get("ok") else _QUOTE_FAILURE_TTL
        if age < ttl:
            return item[1]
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
