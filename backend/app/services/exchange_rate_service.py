import httpx
from datetime import datetime
from typing import Optional, Dict

# In-memory cache: {(date, currency): rate}
_rate_cache: Dict[tuple, Optional[float]] = {}


async def _fetch_rate_frankfurter(date_str: str, currency: str) -> Optional[float]:
    """Fetch rate from Frankfurter API (supports ~30 major currencies)."""
    try:
        async with httpx.AsyncClient(timeout=10.0, follow_redirects=True) as client:
            url = f"https://api.frankfurter.app/{date_str}?from={currency}&to=USD"
            resp = await client.get(url)
            if resp.status_code == 200:
                data = resp.json()
                return data.get("rates", {}).get("USD")
    except Exception:
        pass
    return None


async def _fetch_rate_open_er(date_str: str, currency: str) -> Optional[float]:
    """Fetch rate from open.er-api.com (supports 160+ currencies including KZT)."""
    try:
        async with httpx.AsyncClient(timeout=10.0, follow_redirects=True) as client:
            # open.er-api.com returns latest rates; we use the date for caching only
            url = f"https://open.er-api.com/v6/latest/{currency}"
            resp = await client.get(url)
            if resp.status_code == 200:
                data = resp.json()
                if data.get("result") == "success":
                    return data.get("rates", {}).get("USD")
    except Exception:
        pass
    return None


async def get_usd_exchange_rate(date_str: str, currency: str) -> Optional[float]:
    """
    Fetch the USD exchange rate for a given currency on a given date.
    Returns how many USD 1 unit of `currency` equals.
    e.g. EUR->USD = 1.04 means 1 EUR = 1.04 USD
    
    Tries Frankfurter API first (major currencies), then open.er-api.com
    as fallback (supports 160+ currencies including KZT, RUB, etc.).
    """
    if currency == "USD":
        return 1.0

    # Normalize date
    try:
        dt = datetime.strptime(date_str, "%Y-%m-%d")
        normalized_date = dt.strftime("%Y-%m-%d")
    except ValueError:
        return None

    cache_key = (normalized_date, currency)
    if cache_key in _rate_cache:
        return _rate_cache[cache_key]

    # Try Frankfurter first (more accurate historical rates)
    rate = await _fetch_rate_frankfurter(normalized_date, currency)
    
    # Fallback to open.er-api.com for unsupported currencies (KZT, etc.)
    if rate is None:
        rate = await _fetch_rate_open_er(normalized_date, currency)
    
    _rate_cache[cache_key] = rate
    return rate
