"""Dividend-yield unit normalization at the quote boundary.

yfinance is inconsistent: ``dividendYield`` arrives as a percent (0.31 = 0.31%)
while ``trailingAnnualDividendYield`` and the rate/price fallback arrive as
fractions. market_data_service must expose ``dividend_yield`` as a fraction so
report_service's ``* 100`` produces a percent exactly once.
"""
import sys
import types

import pytest

from app.services import market_data_service as mds


def test_pct_percent_input_resolved_by_cross_check():
    # Live AAPL shape: dividendYield=0.31 (percent), rate=1.08, price=347.9
    assert mds._pct(0.31, cross_check=1.08 / 347.9) == pytest.approx(0.0031, abs=1e-4)


def test_pct_fraction_input_kept_when_cross_check_agrees():
    # trailingAnnualDividendYield=0.003056 (fraction) against rate/price fraction
    assert mds._pct(0.003056, cross_check=1.08 / 347.9) == pytest.approx(0.003056)


def test_pct_high_yield_percent_scaled_down():
    assert mds._pct(4.2, cross_check=0.042) == pytest.approx(0.042)


def test_pct_below_one_percent_without_cross_check_is_ambiguous_passthrough():
    # Documented ambiguity: <=1 with no cross-check cannot be rescaled safely.
    assert mds._pct(0.31) == pytest.approx(0.31)


def test_pct_over_one_without_cross_check_treated_as_percent():
    assert mds._pct(4.2) == pytest.approx(0.042)


def test_pct_zero_missing_and_invalid():
    assert mds._pct(0) == 0.0
    assert mds._pct(None) is None
    assert mds._pct("n/a") is None
    assert mds._pct(float("nan")) is None
    assert mds._pct(-0.5, cross_check=0.003) is None


class _FakeTicker:
    info = {
        "currentPrice": 347.9,
        "dividendRate": 1.08,
        "dividendYield": 0.31,
        "trailingAnnualDividendRate": 1.06,
        "trailingAnnualDividendYield": 0.003056,
        "currency": "USD",
        "fiftyTwoWeekHigh": 400.0,
        "fiftyTwoWeekLow": 170.0,
        "marketCap": 5.1e12,
    }
    fast_info = None

    def __init__(self, symbol):
        self.symbol = symbol

    def history(self, **kwargs):
        return None


def test_fetch_quote_exposes_yield_as_fraction(monkeypatch):
    fake = types.ModuleType("yfinance")
    fake.Ticker = _FakeTicker
    monkeypatch.setitem(sys.modules, "yfinance", fake)
    quote = mds._fetch_quote("AAPL")
    assert quote["ok"] is True
    # AAPL's real yield is ~0.31%, i.e. 0.0031 as a fraction — not 0.31 or 31.
    assert quote["dividend_yield"] == pytest.approx(0.0031, abs=1e-4)


def test_fetch_quote_fraction_yield_passthrough(monkeypatch):
    class Ticker(_FakeTicker):
        info = dict(_FakeTicker.info, dividendYield=0.003056)

    fake = types.ModuleType("yfinance")
    fake.Ticker = Ticker
    monkeypatch.setitem(sys.modules, "yfinance", fake)
    quote = mds._fetch_quote("AAPL")
    assert quote["dividend_yield"] == pytest.approx(0.0031, abs=1e-4)


def test_fetch_quote_fallback_rate_over_price_is_fraction(monkeypatch):
    class Ticker(_FakeTicker):
        info = {k: v for k, v in _FakeTicker.info.items() if "ield" not in k}

    fake = types.ModuleType("yfinance")
    fake.Ticker = Ticker
    monkeypatch.setitem(sys.modules, "yfinance", fake)
    quote = mds._fetch_quote("AAPL")
    assert quote["dividend_yield"] == pytest.approx(1.08 / 347.9, abs=1e-6)


def test_fetch_quote_missing_yield_stays_none(monkeypatch):
    class Ticker(_FakeTicker):
        info = {
            k: v
            for k, v in _FakeTicker.info.items()
            if "ividend" not in k
        }

    fake = types.ModuleType("yfinance")
    fake.Ticker = Ticker
    monkeypatch.setitem(sys.modules, "yfinance", fake)
    quote = mds._fetch_quote("AAPL")
    assert quote["dividend_yield"] is None
    assert quote["dividend_rate"] is None
