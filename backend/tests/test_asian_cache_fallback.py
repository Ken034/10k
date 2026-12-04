"""Read path must serve durable-cache rows that memory does not hold yet."""
from datetime import datetime, timedelta

import pytest

from app.services import asian_stock_service as svc

TICKER = "0700.HK"
PAYLOAD = {
    "profile": {
        "name": "Tencent Holdings",
        "ticker": TICKER,
        "exchange": "HKEX",
        "currency": "HKD",
    },
    "reporting_currency": "CNY",
    "sector": "Technology",
    "market_cap": 420000000000.0,
    "financial_table": [
        {
            "metric_name": "Revenue",
            "unit": "M CNY",
            "values": [{"year": y, "value": 100.0 * y} for y in range(2016, 2026)],
        }
    ],
    "metrics": {"revenue": {"2025": 2500.0}},
}


@pytest.fixture()
def cache_db(tmp_path, monkeypatch):
    db_path = tmp_path / "cache.db"
    monkeypatch.setattr(svc, "_get_db_url", lambda: f"sqlite:///{db_path}")
    monkeypatch.setattr(svc, "_is_postgres", lambda: False)
    svc._init_china_cache_table()
    svc._china_cache.clear()
    yield
    svc._china_cache.clear()


def test_memory_miss_reads_durable_cache(cache_db):
    svc._save_cache_to_db(TICKER, PAYLOAD)
    assert svc._china_cache == {}

    data = svc._get_asian_cache(TICKER)

    assert data is not None
    assert data["profile"]["name"] == "Tencent Holdings"
    assert data["reporting_currency"] == "CNY"
    assert data["financial_table"][0]["metric_name"] == "Revenue"
    assert len(data["financial_table"][0]["values"]) == 10
    assert data["metrics"]["revenue"]["2025"] == 2500.0


def test_served_row_is_remembered_in_memory(cache_db):
    svc._save_cache_to_db(TICKER, PAYLOAD)

    first = svc._get_asian_cache(TICKER)
    assert TICKER in svc._china_cache
    assert svc._get_asian_cache(TICKER) == first


def test_expired_row_is_not_served(cache_db):
    svc._save_cache_to_db(TICKER, PAYLOAD)
    stale = datetime.utcnow() - timedelta(days=svc.CHINA_CACHE_TTL_DAYS + 1)
    with svc._get_db_conn() as conn:
        conn.execute(
            "UPDATE asian_stock_cache SET cached_at = ? WHERE ticker = ?", (stale, TICKER)
        )
        conn.commit()

    assert svc._get_asian_cache(TICKER) is None
    assert TICKER not in svc._china_cache


def test_unknown_ticker_returns_none(cache_db):
    assert svc._get_asian_cache("9999.HK") is None
