"""Weekly value screen: trailing P/E <= 3 with almost no debt, across US, HK and China.

Production (Render) cannot reach Yahoo or Sina, so the screen runs from a host where
those sources answer (scripts/weekly_value_screen.py) and writes straight to the
shared database; the API only reads the stored rows.
"""
import json
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional

import httpx
import yfinance as yf
from yfinance.screener import EquityQuery

PE_MAX = 3.0
# Below this the reported earnings are almost always a broken data point, not a bargain.
PE_MIN = 0.2
DEBT_TO_ASSETS_MAX = 0.10

US_EXCHANGES = ["NMS", "NYQ", "ASE", "NGM", "PCX", "NCM", "NAE"]
HK_EXCHANGES = ["HKG"]
# Banks, insurers and funds carry structurally huge liabilities; "almost no debt"
# is meaningless for them, so the sector is left out of the screen.
SECTORS = [
    "Basic Materials", "Industrials", "Communication Services", "Technology",
    "Consumer Defensive", "Energy", "Real Estate", "Healthcare",
    "Consumer Cyclical", "Utilities",
]
MARKET_CAP_MIN = {"US": 50e6, "HK": 200e6, "CN": 200e6}
PRICE_MIN = {"US": 0.5, "HK": 0.5, "CN": 0.5}
CURRENCY = {"US": "USD", "HK": "HKD", "CN": "CNY"}

SINA_QUOTES_URL = "http://vip.stock.finance.sina.com.cn/quotes_service/api/json_v2.php/Market_Center.getHQNodeData"
SINA_HEADERS = {"Referer": "https://finance.sina.com.cn", "User-Agent": "Mozilla/5.0"}


# --------------------------------------------------------------------------- #
# storage
# --------------------------------------------------------------------------- #
def _db_url() -> str:
    from app.config import settings

    return settings.database_url.replace("postgresql+asyncpg://", "postgresql://").replace(
        "sqlite+aiosqlite:///", "sqlite:///"
    )


def _conn():
    url = _db_url()
    if url.startswith("postgresql"):
        import psycopg

        return psycopg.connect(url, autocommit=False)

    import os
    import sqlite3

    path = url.replace("sqlite:///", "")
    if not os.path.isabs(path):
        path = os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))), path)
    conn = sqlite3.connect(path, timeout=30.0)
    conn.execute("PRAGMA journal_mode=WAL;")
    return conn


def _sql(query: str) -> str:
    """psycopg wants %s placeholders, sqlite wants ?."""
    return query.replace("?", "%s") if _db_url().startswith("postgresql") else query


def _init_tables(conn) -> None:
    cur = conn.cursor()
    cur.execute(
        """
        CREATE TABLE IF NOT EXISTS value_screen_results (
            id SERIAL PRIMARY KEY,
            ticker VARCHAR(20) UNIQUE NOT NULL,
            name VARCHAR(300),
            market VARCHAR(4) NOT NULL,
            exchange VARCHAR(50),
            currency VARCHAR(10),
            price REAL,
            pe REAL,
            market_cap REAL,
            total_debt REAL,
            total_assets REAL,
            equity REAL,
            debt_to_assets REAL,
            balance_sheet_date VARCHAR(20),
            screened_at TIMESTAMP
        )
        """
        if _db_url().startswith("postgresql")
        else """
        CREATE TABLE IF NOT EXISTS value_screen_results (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            ticker VARCHAR(20) UNIQUE NOT NULL,
            name VARCHAR(300),
            market VARCHAR(4) NOT NULL,
            exchange VARCHAR(50),
            currency VARCHAR(10),
            price REAL,
            pe REAL,
            market_cap REAL,
            total_debt REAL,
            total_assets REAL,
            equity REAL,
            debt_to_assets REAL,
            balance_sheet_date VARCHAR(20),
            screened_at TIMESTAMP
        )
        """
    )
    cur.execute(
        """
        CREATE TABLE IF NOT EXISTS value_screen_runs (
            id SERIAL PRIMARY KEY,
            ran_at TIMESTAMP,
            us_band INT, hk_band INT, cn_band INT,
            us_matches INT, hk_matches INT, cn_matches INT,
            pe_max REAL, debt_to_assets_max REAL
        )
        """
        if _db_url().startswith("postgresql")
        else """
        CREATE TABLE IF NOT EXISTS value_screen_runs (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            ran_at TIMESTAMP,
            us_band INT, hk_band INT, cn_band INT,
            us_matches INT, hk_matches INT, cn_matches INT,
            pe_max REAL, debt_to_assets_max REAL
        )
        """
    )
    conn.commit()


# --------------------------------------------------------------------------- #
# candidate universes
# --------------------------------------------------------------------------- #
def _yahoo_band(exchanges: List[str], market_cap_min: float, strict: bool) -> List[Dict[str, Any]]:
    """Listings Yahoo already knows trade under the P/E ceiling.

    strict=False returns the whole P/E band (used for the reported universe size);
    strict=True applies the market-cap, sector and revenue guards.
    """
    operands = [
        EquityQuery("is-in", ["exchange"] + exchanges),
        EquityQuery("gt", ["peratio.lasttwelvemonths", 0]),
        EquityQuery("lte", ["peratio.lasttwelvemonths", PE_MAX]),
    ]
    if strict:
        operands += [
            EquityQuery("is-in", ["sector"] + SECTORS),
            EquityQuery("gt", ["lastclosemarketcap.lasttwelvemonths", market_cap_min]),
            EquityQuery("gt", ["totalrevenues.lasttwelvemonths", 0]),
        ]
    query = EquityQuery("and", operands)

    quotes: List[Dict[str, Any]] = []
    offset = 0
    while True:
        response = yf.screen(query, size=250, offset=offset, sortField="peratio.lasttwelvemonths", sortAsc=True)
        page = response.get("quotes") or []
        quotes += page
        if len(page) < 250:
            break
        offset += 250
        time.sleep(0.2)
    return quotes


def _sina_band() -> List[Dict[str, Any]]:
    """Every Shanghai/Shenzhen A-share with a positive P/E at or under the ceiling.

    Sina serves the market sorted by P/E, so paging stops once a whole page is
    above the ceiling.
    """
    rows: List[Dict[str, Any]] = []
    with httpx.Client(headers=SINA_HEADERS, timeout=40, follow_redirects=True) as client:
        for page in range(1, 81):
            batch = None
            for attempt in range(3):
                try:
                    response = client.get(
                        SINA_QUOTES_URL,
                        params={"page": page, "num": 100, "sort": "per", "asc": 1, "node": "hs_a", "symbol": "", "_s_r_a": "init"},
                    )
                except httpx.HTTPError:
                    time.sleep(1.5 * (attempt + 1))
                    continue
                text = response.text.strip()
                if text.startswith("["):
                    batch = json.loads(text)
                    break
                time.sleep(1.5 * (attempt + 1))
            if not batch:
                break
            pers = []
            for row in batch:
                try:
                    per = float(row.get("per") or 0)
                except (TypeError, ValueError):
                    per = 0.0
                pers.append(per)
                if 0 < per <= PE_MAX:
                    rows.append(row)
            if min(pers) > PE_MAX:
                break
            time.sleep(0.15)
    return rows


# --------------------------------------------------------------------------- #
# per-company verification
# --------------------------------------------------------------------------- #
def _num(frame, label, column):
    if label not in frame.index:
        return None
    try:
        value = float(frame.loc[label][column])
    except (TypeError, ValueError):
        return None
    return value if value == value else None


def _balance_sheet(symbol: str) -> Optional[Dict[str, Any]]:
    try:
        frame = yf.Ticker(symbol).balance_sheet
    except Exception:
        return None
    if frame is None or frame.empty:
        return None
    column = frame.columns[0]
    debt = _num(frame, "Total Debt", column)
    if debt is None:
        long_term = _num(frame, "Long Term Debt", column)
        current = _num(frame, "Current Debt", column)
        if long_term is None and current is None:
            return None
        debt = (long_term or 0.0) + (current or 0.0)
    return {
        "date": str(column)[:10],
        "debt": debt,
        "assets": _num(frame, "Total Assets", column),
        "equity": _num(frame, "Stockholders Equity", column),
    }


def _verify(candidate: Dict[str, Any]) -> Optional[Dict[str, Any]]:
    sheet = _balance_sheet(candidate["ticker"])
    if not sheet or not sheet["assets"] or sheet["assets"] <= 0:
        return None
    if not sheet["equity"] or sheet["equity"] <= 0:
        return None
    ratio = sheet["debt"] / sheet["assets"]
    if ratio > DEBT_TO_ASSETS_MAX:
        return None

    pe = candidate["pe"]
    name = candidate["name"]
    try:
        info = yf.Ticker(candidate["ticker"]).info or {}
    except Exception:
        info = {}
    trailing_pe = info.get("trailingPE")
    if isinstance(trailing_pe, (int, float)) and trailing_pe > 0:
        if trailing_pe < PE_MIN or trailing_pe > PE_MAX:
            return None
        pe = float(trailing_pe)
    if info.get("longName"):
        name = info["longName"]

    return {
        "ticker": candidate["ticker"],
        "name": name,
        "market": candidate["market"],
        "exchange": candidate["exchange"],
        "currency": CURRENCY[candidate["market"]],
        "price": candidate["price"],
        "pe": round(pe, 2),
        "market_cap": candidate["market_cap"],
        "total_debt": sheet["debt"],
        "total_assets": sheet["assets"],
        "equity": sheet["equity"],
        "debt_to_assets": round(ratio, 4),
        "balance_sheet_date": sheet["date"],
    }


def _yahoo_candidates(quotes: List[Dict[str, Any]], market: str) -> List[Dict[str, Any]]:
    out = []
    for quote in quotes:
        if quote.get("quoteType") != "EQUITY":
            continue
        price = quote.get("regularMarketPrice")
        market_cap = quote.get("marketCap")
        eps = quote.get("epsTrailingTwelveMonths")
        if not price or price < PRICE_MIN[market] or not market_cap or not eps or eps <= 0:
            continue
        if market_cap < MARKET_CAP_MIN[market]:
            continue
        pe = price / eps
        if pe < PE_MIN or pe > PE_MAX:
            continue
        out.append(
            {
                "ticker": quote["symbol"],
                "name": quote.get("longName") or quote.get("shortName") or quote["symbol"],
                "market": market,
                "exchange": quote.get("fullExchangeName") or quote.get("exchange") or "",
                "price": float(price),
                "pe": pe,
                "market_cap": float(market_cap),
            }
        )
    return out


def _sina_candidates(rows: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    out = []
    for row in rows:
        try:
            price = float(row.get("trade") or 0)
            market_cap = float(row.get("mktcap") or 0) * 10000  # Sina quotes 万元
            pe = float(row.get("per") or 0)
        except (TypeError, ValueError):
            continue
        if price < PRICE_MIN["CN"] or market_cap < MARKET_CAP_MIN["CN"] or pe < PE_MIN:
            continue
        code = row.get("symbol") or ""
        if len(code) < 3:
            continue
        suffix = ".SS" if code.startswith("sh") else ".SZ"
        out.append(
            {
                "ticker": code[2:] + suffix,
                "name": row.get("name") or code,
                "market": "CN",
                "exchange": "Shanghai" if suffix == ".SS" else "Shenzhen",
                "price": price,
                "pe": pe,
                "market_cap": market_cap,
            }
        )
    return out


# --------------------------------------------------------------------------- #
# run / read
# --------------------------------------------------------------------------- #
def run_screen() -> Dict[str, Any]:
    us_band = _yahoo_band(US_EXCHANGES, MARKET_CAP_MIN["US"], strict=False)
    hk_band = _yahoo_band(HK_EXCHANGES, MARKET_CAP_MIN["HK"], strict=False)
    cn_band = _sina_band()

    candidates = (
        _yahoo_candidates(_yahoo_band(US_EXCHANGES, MARKET_CAP_MIN["US"], strict=True), "US")
        + _yahoo_candidates(_yahoo_band(HK_EXCHANGES, MARKET_CAP_MIN["HK"], strict=True), "HK")
        + _sina_candidates(cn_band)
    )

    with ThreadPoolExecutor(max_workers=8) as pool:
        matches = [row for row in pool.map(_verify, candidates) if row]

    matches.sort(key=lambda row: (row["pe"], row["debt_to_assets"]))
    ran_at = datetime.now(timezone.utc).replace(tzinfo=None)
    counts = {market: sum(1 for row in matches if row["market"] == market) for market in ("US", "HK", "CN")}

    conn = _conn()
    try:
        _init_tables(conn)
        cur = conn.cursor()
        cur.execute("DELETE FROM value_screen_results")
        for row in matches:
            cur.execute(
                _sql(
                    """
                    INSERT INTO value_screen_results
                        (ticker, name, market, exchange, currency, price, pe, market_cap,
                         total_debt, total_assets, equity, debt_to_assets, balance_sheet_date, screened_at)
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                    """
                ),
                (
                    row["ticker"], row["name"], row["market"], row["exchange"], row["currency"],
                    row["price"], row["pe"], row["market_cap"], row["total_debt"], row["total_assets"],
                    row["equity"], row["debt_to_assets"], row["balance_sheet_date"], ran_at,
                ),
            )
        cur.execute(
            _sql(
                """
                INSERT INTO value_screen_runs
                    (ran_at, us_band, hk_band, cn_band, us_matches, hk_matches, cn_matches, pe_max, debt_to_assets_max)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                """
            ),
            (ran_at, len(us_band), len(hk_band), len(cn_band), counts["US"], counts["HK"], counts["CN"], PE_MAX, DEBT_TO_ASSETS_MAX),
        )
        conn.commit()
    finally:
        conn.close()

    return {
        "ran_at": ran_at.isoformat(),
        "band": {"US": len(us_band), "HK": len(hk_band), "CN": len(cn_band)},
        "matches": counts,
        "results": matches,
    }


def get_latest() -> Dict[str, Any]:
    conn = _conn()
    try:
        cur = conn.cursor()
        try:
            cur.execute("SELECT 1 FROM value_screen_results LIMIT 1")
        except Exception:
            conn.rollback()
            _init_tables(conn)
            cur = conn.cursor()
        cur.execute(
            """
            SELECT ticker, name, market, exchange, currency, price, pe, market_cap,
                   total_debt, total_assets, equity, debt_to_assets, balance_sheet_date, screened_at
            FROM value_screen_results
            ORDER BY pe ASC, debt_to_assets ASC
            """
        )
        columns = [description[0] for description in cur.description]
        results = [dict(zip(columns, row)) for row in cur.fetchall()]

        cur.execute(
            """
            SELECT ran_at, us_band, hk_band, cn_band, us_matches, hk_matches, cn_matches
            FROM value_screen_runs
            ORDER BY ran_at DESC
            LIMIT 1
            """
        )
        run = cur.fetchone()
    finally:
        conn.close()

    payload: Dict[str, Any] = {
        "criteria": {"pe_max": PE_MAX, "debt_to_assets_max": DEBT_TO_ASSETS_MAX},
        "as_of": None,
        "markets": [],
        "results": [],
    }
    if run:
        payload["as_of"] = run[0].isoformat() if hasattr(run[0], "isoformat") else str(run[0])
        payload["markets"] = [
            {"market": "US", "band": run[1], "matches": run[4]},
            {"market": "HK", "band": run[2], "matches": run[5]},
            {"market": "CN", "band": run[3], "matches": run[6]},
        ]
    for row in results:
        row["screened_at"] = row["screened_at"].isoformat() if hasattr(row["screened_at"], "isoformat") else row["screened_at"]
    payload["results"] = results
    return payload
