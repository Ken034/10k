"""Peer comparison tests. All reports and FX rates are faked; no network."""
import asyncio

import pytest

from app.services import peer_service

YEAR_LIST = [2021, 2022, 2023, 2024, 2025]


def _series(values):
    return list(values)


def make_report(
    ticker,
    name,
    *,
    revenue=None,
    nii=None,
    market_cap=1_000_000.0,
    pe=20.0,
    rating=3,
    sic=None,
    sector="industrial",
    trading_currency="USD",
    reporting_currency="USD",
    fx_to_trading=1.0,
    net_margin=None,
    roe=15.0,
    years=None,
):
    years = years or YEAR_LIST
    revenue_series = revenue if revenue is not None else [None] * len(years)
    nii_series = nii if nii is not None else [None] * len(years)
    return {
        "meta": {
            "ticker": ticker,
            "name": name,
            "exchange": "US",
            "sector": sector,
            "sic": sic,
            "trading_currency": trading_currency,
            "reporting_currency": reporting_currency,
            "fx_to_trading": fx_to_trading,
            "quote_as_of": "2026-01-02T00:00:00+00:00",
            "as_of": "2026-01-02T00:00:00+00:00",
        },
        "quote": {"market_cap": market_cap},
        "history": {
            "fiscal_years": years,
            "income": {
                "revenue": revenue_series,
                "net_margin": net_margin if net_margin is not None else [10.0] * len(years),
            },
            "financial": {"net_interest_income": nii_series},
            "ratios": {"roe": [roe] * len(years)},
        },
        "growth": {"revenue": {"y1": 5.0}},
        "valuation": {
            "pe": pe,
            "target": {"rating": rating, "rating_label": "Hold" if rating == 3 else "Buy"},
        },
    }


@pytest.fixture(autouse=True)
def isolate(monkeypatch):
    peer_service.clear_peer_cache()

    async def fake_fx(_date, currency):
        return {"USD": 1.0, "HKD": 0.128, "CNY": 0.14}.get(currency)

    monkeypatch.setattr(peer_service, "get_usd_exchange_rate", fake_fx)
    yield
    peer_service.clear_peer_cache()


def _install_reports(monkeypatch, reports):
    calls = {"count": 0}

    async def fake_get_report(_session, ticker):
        calls["count"] += 1
        return reports.get(ticker.upper())

    monkeypatch.setattr(peer_service, "get_report_for_ticker", fake_get_report)
    return calls


def test_us_peers_exclude_subject_rank_by_revenue_and_cache(monkeypatch):
    reports = {
        "AAPL": make_report("AAPL", "Apple Inc.", revenue=[300000, 320000, 350000, 380000, 400000], sic="3571"),
        "MSFT": make_report("MSFT", "Microsoft", revenue=[180000, 200000, 220000, 240000, 250000], sic="7372"),
        "GOOGL": make_report("GOOGL", "Alphabet", revenue=[250000, 280000, 300000, 330000, 350000], sic="7372"),
        "AMZN": make_report("AMZN", "Amazon", revenue=[470000, 510000, 570000, 620000, 650000], sic="5961"),
        "META": make_report("META", "Meta", revenue=[110000, 120000, 135000, 150000, 160000], sic="7372"),
        "NVDA": make_report("NVDA", "NVIDIA", revenue=[16000, 27000, 60000, 100000, 130000], sic="3674"),
        "AVGO": make_report("AVGO", "Broadcom", revenue=[27000, 33000, 40000, 45000, 50000], sic="3674"),
        "ORCL": make_report("ORCL", "Oracle", revenue=[40000, 43000, 46000, 50000, 53000], sic="7372"),
        "CRM": make_report("CRM", "Salesforce", revenue=[26000, 29000, 31000, 33000, 26000], sic="7372"),
        "AMD": make_report("AMD", "AMD", revenue=[16000, 23000, 22000, 25000, 26000], sic="3674"),
        "INTC": make_report("INTC", "Intel", revenue=[79000, 63000, 54000, 53000, 52000], sic="3674"),
    }
    calls = _install_reports(monkeypatch, reports)

    result = asyncio.run(peer_service.get_peers(None, "AAPL", limit=6, extra="CRM"))

    assert result["selection"]["industry_key"] == "sic:technology"
    assert result["selection"]["industry_source"] == "sec_sic"
    assert result["subject"]["ticker"] == "AAPL"
    assert result["subject"]["is_subject"] is True
    tickers = [row["ticker"] for row in result["peers"]]
    assert "AAPL" not in tickers
    assert len(tickers) == len(set(tickers))
    assert tickers[0] == "GOOGL"
    assert tickers[1] == "MSFT"
    assert result["peers"][-1]["ticker"] == "CRM"
    assert result["peers"][-1]["selection_reason"] == "user-added"
    assert result["selection"]["cross_market_used"] is False
    assert result["subject"]["rating"] == 3
    assert result["subject"]["report_url"] == "/company/AAPL/report"

    first_call_count = calls["count"]
    again = asyncio.run(peer_service.get_peers(None, "AAPL", limit=6, extra="CRM"))
    assert again == result
    assert calls["count"] == first_call_count


def test_bank_peers_use_net_interest_income(monkeypatch):
    reports = {
        "JPM": make_report(
            "JPM", "JPMorgan Chase", nii=[70000, 75000, 82000, 88000, 92000], sic="6022", sector="bank"
        ),
        "BAC": make_report("BAC", "Bank of America", nii=[45000, 48000, 52000, 55000, 57000], sic="6021", sector="bank"),
        "C": make_report("C", "Citigroup", nii=[42000, 44000, 46000, 48000, 50000], sic="6021", sector="bank"),
        "WFC": make_report("WFC", "Wells Fargo", nii=[40000, 42000, 47000, 52000, 55000], sic="6021", sector="bank"),
        "GS": make_report("GS", "Goldman Sachs", nii=[38000, 40000, 42000, 45000, 47000], sic="6211", sector="bank"),
        "MS": make_report("MS", "Morgan Stanley", nii=[40000, 44000, 48000, 51000, 54000], sic="6211", sector="bank"),
    }
    _install_reports(monkeypatch, reports)

    result = asyncio.run(peer_service.get_peers(None, "JPM", limit=6))

    assert result["selection"]["industry_key"] == "sic:banks"
    assert result["subject"]["revenue_basis"] == "net_interest_income"
    assert result["subject"]["revenue"] == 92000.0
    assert result["peers"][0]["revenue_basis"] == "net_interest_income"
    assert all(row["ticker"] != "JPM" for row in result["peers"])


def test_hk_peers_fall_back_cross_market_when_local_set_is_small(monkeypatch):
    reports = {
        "0700.HK": make_report(
            "0700.HK",
            "Tencent",
            revenue=[400000, 450000, 500000, 550000, 600000],
            market_cap=3_500_000_000_000,
            trading_currency="HKD",
            reporting_currency="CNY",
            fx_to_trading=1.08,
        ),
        "9988.HK": make_report(
            "9988.HK",
            "Alibaba",
            revenue=[700000, 750000, 800000, 850000, 900000],
            market_cap=1_700_000_000_000,
            trading_currency="HKD",
            reporting_currency="CNY",
            fx_to_trading=1.08,
        ),
        "002415.SZ": make_report(
            "002415.SZ",
            "Hikvision",
            revenue=[60000, 65000, 70000, 75000, 80000],
            market_cap=300_000_000_000,
            trading_currency="CNY",
            reporting_currency="CNY",
        ),
        "000725.SZ": make_report(
            "000725.SZ",
            "BOE",
            revenue=[70000, 75000, 80000, 85000, 90000],
            market_cap=150_000_000_000,
            trading_currency="CNY",
            reporting_currency="CNY",
        ),
        "002475.SZ": make_report(
            "002475.SZ",
            "Luxshare",
            revenue=[80000, 85000, 90000, 95000, 100000],
            market_cap=250_000_000_000,
            trading_currency="CNY",
            reporting_currency="CNY",
        ),
        "MSFT": make_report("MSFT", "Microsoft", revenue=[250000], sic="7372"),
    }
    _install_reports(monkeypatch, reports)
    monkeypatch.setattr(peer_service, "_lookup_asian_industry", lambda _ticker: None)

    result = asyncio.run(peer_service.get_peers(None, "0700.HK", limit=4))

    assert result["selection"]["industry_key"].startswith("akshare:")
    assert result["selection"]["industry_source"] == "akshare_seed"
    assert result["selection"]["cross_market_used"] is True
    peers = result["peers"]
    assert len(peers) == 4
    cross = [row for row in peers if row["cross_market"]]
    assert cross
    assert all(row["market"] != "HK" for row in cross)
    assert any("cross-market" in note for note in result["selection"]["notes"])


def test_cn_peers_keep_partial_nulls_and_skip_partial_fiscal_period(monkeypatch):
    reports = {
        "600519.SS": make_report(
            "600519.SS",
            "Moutai",
            revenue=[110000, 125000, 150000, 174000, 172000],
            market_cap=1_800_000_000_000,
            trading_currency="CNY",
            reporting_currency="CNY",
            pe=22.0,
            rating=2,
        ),
        "000858.SZ": make_report(
            "000858.SZ",
            "Wuliangye",
            revenue=[66000, 74000, 83000, 89000, 40000],
            market_cap=None,
            trading_currency="CNY",
            reporting_currency="CNY",
            pe=None,
            rating=None,
        ),
        "000568.SZ": make_report(
            "000568.SZ",
            "Luzhou Laojiao",
            revenue=[20000, 25000, 30000, 35000, 38000],
            market_cap=250_000_000_000,
            trading_currency="CNY",
            reporting_currency="CNY",
        ),
        "600809.SS": make_report(
            "600809.SS",
            "Fenjiu",
            revenue=[14000, 18000, 22000, 26000, 30000],
            market_cap=220_000_000_000,
            trading_currency="CNY",
            reporting_currency="CNY",
        ),
        "002304.SZ": make_report(
            "002304.SZ",
            "Yanghe",
            revenue=[25000, 28000, 30000, 33000, 34000],
            market_cap=130_000_000_000,
            trading_currency="CNY",
            reporting_currency="CNY",
        ),
    }
    _install_reports(monkeypatch, reports)
    monkeypatch.setattr(
        peer_service, "_lookup_asian_industry", lambda _ticker: "酒、饮料和精制茶制造业"
    )

    result = asyncio.run(peer_service.get_peers(None, "600519.SS", limit=4))

    assert result["selection"]["industry_key"] == "akshare:酒、饮料和精制茶制造业"
    assert result["selection"]["industry_source"] == "akshare"
    wuliangye = next(row for row in result["peers"] if row["ticker"] == "000858.SZ")
    assert wuliangye["revenue_fy"] == 2024
    assert wuliangye["revenue_partial_period"] is True
    assert wuliangye["revenue_local"] == 89000
    assert wuliangye["market_cap"] is None
    assert wuliangye["pe"] is None
    assert wuliangye["rating"] is None
    assert wuliangye["revenue"] is not None


def test_peer_without_usable_statements_is_excluded(monkeypatch):
    reports = {
        "AAPL": make_report("AAPL", "Apple", revenue=[300000, 350000, 380000, 400000, 420000], sic="3571"),
        "MSFT": make_report("MSFT", "Microsoft", revenue=[200000, 220000, 240000, 260000, 280000], sic="7372"),
        "GOOGL": make_report("GOOGL", "Alphabet", revenue=[250000, 280000, 300000, 330000, 350000], sic="7372"),
        "META": make_report("META", "Meta", revenue=[120000, 130000, 140000, 150000, 160000], sic="7372"),
        "NVDA": make_report("NVDA", "NVIDIA", revenue=[20000, 30000, 60000, 100000, 130000], sic="3674"),
        "AVGO": make_report("AVGO", "Broadcom", revenue=[25000, 30000, 35000, 42000, 50000], sic="3674"),
        "ORCL": make_report("ORCL", "Oracle", revenue=[40000, 43000, 46000, 50000, 53000], sic="7372"),
        "AMD": make_report(
            "AMD",
            "AMD",
            revenue=[None, None, None, None, None],
            market_cap=None,
            sic="3674",
        ),
        "CRM": make_report(
            "CRM",
            "Salesforce",
            revenue=[10000, 12000, 14000, 16000, 18000],
            years=[2012, 2013, 2014, 2015, 2016],
            sic="7372",
        ),
    }
    _install_reports(monkeypatch, reports)

    result = asyncio.run(peer_service.get_peers(None, "AAPL", limit=6))

    tickers = [row["ticker"] for row in result["peers"]]
    assert "AMD" not in tickers
    assert "CRM" not in tickers
    assert "AAPL" not in tickers
    assert len(tickers) == len(set(tickers))
