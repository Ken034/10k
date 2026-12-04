"""Unit tests for the 1-page report builder.

Fixtures mimic the metric maps produced by ``financial_calculator`` (SEC) and
``asian_stock_service`` (AKShare). No network access is used.
"""
from datetime import datetime, timezone

import pytest

from app.services.report_service import (
    build_asia_report,
    build_us_report,
    fiscal_years_from_metrics,
    metrics_from_table,
    series_from_metrics,
)

YEARS = list(range(2015, 2025))


def _years(start: int, n: int):
    return list(range(start, start + n))


def _series(years, start, step, digits=2):
    return {y: round(start + step * i, digits) for i, y in enumerate(years)}


def _quote(**overrides):
    base = {
        "ok": True,
        "price": 150.0,
        "market_cap": 2_400_000_000_000.0,
        "shares_outstanding": 4_400_000_000.0,
        "trailing_eps": 5.5,
        "dividend_yield": 0.005,
        "beta": 1.2,
        "week52_high": 180.0,
        "week52_low": 120.0,
        "trading_currency": "USD",
        "reporting_currency": "USD",
        "business_summary": "Apple designs consumer electronics.",
        "industry": "Consumer Electronics",
        "website": "https://apple.com",
        "employees": 160000,
        "as_of": "2024-12-31T00:00:00+00:00",
        "source": "Yahoo Finance (yfinance)",
    }
    base.update(overrides)
    return base


@pytest.fixture
def aapl_metrics():
    return {
        "shares_outstanding": _series(YEARS, 5_800, -120, 0),
        "revenue": _series(YEARS, 230_000, 6_000),
        "operating_income": _series(YEARS, 60_000, 2_000),
        "net_profit": _series(YEARS, 52_000, 1_800),
        "pretax_income": _series(YEARS, 65_000, 2_000),
        "income_tax_rate": {y: 16.0 for y in YEARS},
        "eps_diluted": _series(YEARS, 2.3, 0.22, 4),
        "dividends_per_share": _series(YEARS, 0.5, 0.05, 4),
        "stockholders_equity": _series(YEARS, 110_000, 2_000),
        "total_assets": _series(YEARS, 300_000, 8_000),
        "long_term_debt": _series(YEARS, 60_000, -1_000),
        "cfo": _series(YEARS, 60_000, 4_000),
        "capex": _series(YEARS, 10_000, 500),
        "depreciation": _series(YEARS, 8_000, 300),
        "interest_expense": {y: 3_000 for y in YEARS},
    }


@pytest.fixture
def jpm_metrics():
    years = _years(2015, 10)
    return {
        "shares_outstanding": _series(years, 3_600, -50, 0),
        "net_interest_income": _series(years, 45_000, 2_000),
        "noninterest_revenue": _series(years, 30_000, 1_000),
        "noninterest_expense": _series(years, 50_000, 1_500),
        "net_profit": _series(years, 22_000, 2_000),
        "total_assets": _series(years, 2_500_000, 50_000),
        "loans": _series(years, 900_000, 30_000),
        "loan_loss_provision": _series(years, 5_000, -300),
        "long_term_debt": _series(years, 300_000, 2_000),
        "stockholders_equity": _series(years, 250_000, 3_000),
        "eps_diluted": _series(years, 5.5, 0.5, 4),
        "dividends_per_share": _series(years, 1.6, 0.2, 4),
        "cfo": _series(years, 30_000, 2_000),
        "capex": _series(years, 8_000, 500),
    }


@pytest.fixture
def tencent_data():
    years = _years(2015, 10)
    metrics = {
        "shares_outstanding": _series(years, 9_500, 50, 0),
        "revenue": _series(years, 100_000, 25_000),
        "operating_income": _series(years, 35_000, 8_000),
        "net_profit": _series(years, 30_000, 7_000),
        "pretax_income": _series(years, 38_000, 8_000),
        "income_tax_rate": {y: 18.0 for y in years},
        "eps_diluted": _series(years, 3.0, 0.7, 4),
        "stockholders_equity": _series(years, 150_000, 40_000),
        "total_assets": _series(years, 300_000, 60_000),
        "long_term_debt": _series(years, 80_000, 5_000),
        "cfo": _series(years, 40_000, 10_000),
        "capex": _series(years, 12_000, 3_000),
        "dividends_per_share_trading": _series(years, 0.4, 0.1, 4),
        "depreciation": _series(years, 8_000, 2_000),
    }
    return {
        "profile": {
            "name": "Tencent Holdings Limited",
            "ticker": "0700.HK",
            "exchange": "HKEX",
            "currency": "HKD",
        },
        "reporting_currency": "CNY",
        "sector": "industrial",
        "market_cap": 3_000_000_000_000.0,
        "financial_table": [],
        "metrics": metrics,
    }


@pytest.fixture
def moutai_data():
    years = _years(2015, 10)
    metrics = {
        "shares_outstanding": {y: 1_256.0 for y in years},
        "revenue": _series(years, 30_000, 8_000),
        "operating_income": _series(years, 20_000, 6_000),
        "net_profit": _series(years, 15_000, 5_000),
        "pretax_income": _series(years, 20_000, 6_000),
        "income_tax_rate": {y: 25.0 for y in years},
        "eps_diluted": _series(years, 12.0, 4.0, 4),
        "stockholders_equity": _series(years, 80_000, 20_000),
        "total_assets": _series(years, 150_000, 30_000),
        "long_term_debt": {y: 0.0 for y in years},
        "cfo": _series(years, 20_000, 6_000),
        "dividends_per_share_trading": _series(years, 5.0, 2.0, 4),
        "depreciation": _series(years, 2_000, 500),
    }
    return {
        "profile": {
            "name": "Kweichow Moutai Co., Ltd.",
            "ticker": "600519.SS",
            "exchange": "Shanghai Stock Exchange",
            "currency": "CNY",
        },
        "reporting_currency": "CNY",
        "sector": "industrial",
        "market_cap": 1_800_000_000_000.0,
        "financial_table": [],
        "metrics": metrics,
    }


def test_aapl_full_report(aapl_metrics):
    report = build_us_report(
        ticker="AAPL",
        name="Apple Inc.",
        exchange="NASDAQ",
        sector_bucket="regular",
        metrics_map=aapl_metrics,
        quote=_quote(),
        trading_currency="USD",
        reporting_currency="USD",
        fx_to_trading=1.0,
    )

    assert report["meta"]["ticker"] == "AAPL"
    assert report["meta"]["partial"] is False
    assert report["meta"]["reporting_currency"] == "USD"
    assert len(report["history"]["fiscal_years"]) == 10
    assert len(report["history"]["per_share"]["eps"]) == 10
    assert report["quote"]["price"] == 150.0
    assert report["valuation"]["pe"] == pytest.approx(150.0 / 5.5, rel=1e-3)
    assert report["valuation"]["pb"] is not None
    assert report["valuation"]["target"]["rating"] in (1, 2, 3, 4, 5)
    assert report["valuation"]["target"]["annualized_return_pct"] is not None
    assert any("History & development" in note for note in report["footnotes"])
    assert report["story"]["milestones"]


def test_jpm_bank_template(jpm_metrics):
    report = build_us_report(
        ticker="JPM",
        name="JPMorgan Chase & Co.",
        exchange="NYSE",
        sector_bucket="banking",
        metrics_map=jpm_metrics,
        quote=_quote(price=200.0, market_cap=580_000_000_000.0, trailing_eps=16.0),
        trading_currency="USD",
        reporting_currency="USD",
        fx_to_trading=1.0,
    )

    assert report["meta"]["sector"] == "bank"
    assert report["history"]["financial"]["net_interest_income"][-1] is not None
    assert report["history"]["financial"]["loans"][-1] is not None
    assert all(v is None for v in report["history"]["ratios"]["roic"])
    assert any("Financial-sector template" in note for note in report["footnotes"])


def test_tencent_cross_currency(tencent_data):
    quote = _quote(
        price=350.0,
        market_cap=3_000_000_000_000.0,
        shares_outstanding=9_600_000_000.0,
        trailing_eps=20.0,
        trading_currency="HKD",
        reporting_currency="CNY",
        business_summary="Tencent provides internet services.",
        as_of="2024-12-31T00:00:00+00:00",
    )
    report = build_asia_report(
        ticker="0700.HK", data=tencent_data, quote=quote, fx_to_trading=1.08
    )

    assert report["meta"]["trading_currency"] == "HKD"
    assert report["meta"]["reporting_currency"] == "CNY"
    assert report["meta"]["fx_to_trading"] == pytest.approx(1.08)
    # Price stays in HKD. The quote's trailing EPS is in the trading currency
    # too, so both sides convert and the multiple is currency-invariant; the
    # reporting-currency conversion is exercised by the statement-EPS path.
    assert report["quote"]["price"] == 350.0
    assert report["valuation"]["pe"] == pytest.approx(350.0 / 20.0, rel=1e-2)
    assert report["quote"]["pb"] is not None
    assert any("FX used" in note and "CNY" in note and "HKD" in note for note in report["footnotes"])


def test_tencent_missing_fx_suppresses_multiples(tencent_data):
    quote = _quote(
        price=350.0,
        trading_currency="HKD",
        reporting_currency="CNY",
        trailing_eps=20.0,
    )
    report = build_asia_report(
        ticker="0700.HK", data=tencent_data, quote=quote, fx_to_trading=None
    )

    assert report["meta"]["partial"] is True
    assert report["valuation"]["pe"] is None
    assert report["valuation"]["pb"] is None
    assert "fx" in report["missing_fields"]
    assert report["valuation"]["target"]["rating"] is None
    assert "FX" in report["missing"]["fx"]


def test_moutai_local_currency_and_partial(moutai_data):
    # No capex in this fixture: the report should stay 200/partial with a reason.
    quote = _quote(
        price=1500.0,
        market_cap=1_884_000_000_000.0,
        shares_outstanding=1_256_000_000.0,
        trailing_eps=60.0,
        trading_currency="CNY",
        reporting_currency="CNY",
        as_of="2024-12-31T00:00:00+00:00",
    )
    report = build_asia_report(
        ticker="600519.SS", data=moutai_data, quote=quote, fx_to_trading=1.0
    )

    assert report["meta"]["partial"] is True
    assert "capex" in report["missing_fields"]
    assert "Capital expenditure" in report["missing"]["capex"]
    assert report["meta"]["fx_to_trading"] == 1.0
    assert report["valuation"]["pe"] == pytest.approx(1500.0 / 60.0, rel=1e-2)


def test_rating_suppressed_for_negative_eps(aapl_metrics):
    metrics = {k: dict(v) for k, v in aapl_metrics.items()}
    metrics["eps_diluted"][YEARS[-1]] = -1.0
    report = build_us_report(
        ticker="LOSS",
        name="Loss Co.",
        exchange="NASDAQ",
        sector_bucket="regular",
        metrics_map=metrics,
        quote=_quote(trailing_eps=-0.5),
        trading_currency="USD",
        reporting_currency="USD",
        fx_to_trading=1.0,
    )
    target = report["valuation"]["target"]
    assert target["rating"] is None
    assert target["rating_label"] == "Not rated"
    assert "EPS" in target["rating_reason"]


def test_rating_suppressed_for_short_history():
    years = _years(2022, 3)
    metrics = {
        "shares_outstanding": {y: 100.0 for y in years},
        "revenue": _series(years, 1_000, 100),
        "net_profit": _series(years, 100, 10),
        "eps_diluted": _series(years, 1.0, 0.1, 4),
        "stockholders_equity": _series(years, 500, 50),
        "cfo": _series(years, 120, 10),
        "capex": _series(years, 20, 2),
    }
    quote = _quote(price=20.0, market_cap=2_000.0, shares_outstanding=100.0, trailing_eps=1.4)
    report = build_us_report(
        ticker="NEW",
        name="New Co.",
        exchange="NYSE",
        sector_bucket="regular",
        metrics_map=metrics,
        quote=quote,
        trading_currency="USD",
        reporting_currency="USD",
        fx_to_trading=1.0,
    )
    assert report["valuation"]["target"]["rating"] is None
    assert "5 years" in report["valuation"]["target"]["rating_reason"]


def test_missing_quote_is_partial(tencent_data):
    report = build_asia_report(
        ticker="0700.HK",
        data=tencent_data,
        quote={"ok": False, "error": "timeout", "as_of": datetime.now(timezone.utc).isoformat()},
        fx_to_trading=None,
    )
    assert report["meta"]["partial"] is True
    assert "price" in report["missing_fields"]
    # Market cap survives a failed quote: it falls back to the latest statement
    # share count, so only price-dependent fields are reported missing.
    assert "market_cap" not in report["missing_fields"]
    assert report["history"]["fiscal_years"]


def test_legacy_table_fallback():
    table = [
        {
            "metric_name": "Revenue ($M)",
            "unit": "$M",
            "values": [{"year": 2022, "value": 100.0}, {"year": 2023, "value": 120.0}],
        },
        {
            "metric_name": "Net Profit ($M)",
            "unit": "$M",
            "values": [{"year": 2022, "value": 10.0}, {"year": 2023, "value": 12.0}],
        },
    ]
    metrics = metrics_from_table(table)
    years = fiscal_years_from_metrics(metrics)
    series = series_from_metrics(metrics, years)
    assert years == [2022, 2023]
    assert series["revenue"] == [100.0, 120.0]
    assert series["net_income"] == [10.0, 12.0]


def test_string_year_keys_from_akshare_are_matched():
    metrics = {
        "revenue": {"2023": 90.0, "2024": 100.0},
        "net_profit": {"2023": 9.0, "2024": 11.0},
        "eps_diluted": {"2023": 1.5, "2024": 1.8},
    }
    years = fiscal_years_from_metrics(metrics)
    series = series_from_metrics(metrics, years)
    assert years == [2023, 2024]
    assert series["revenue"] == [90.0, 100.0]
    assert series["net_income"] == [9.0, 11.0]
    assert series["eps"] == [1.5, 1.8]
