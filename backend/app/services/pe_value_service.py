"""Weekly P/E-under-3 screen over the cached US, Hong Kong and China universe.

The production host cannot rely on a live market screener, so the screen reads
the listings already cached in ``value_screen_results`` (US/HK/CN quotes with a
full debt figure) and ``asian_stock_cache`` (HK/CN statements). A weekly job
snapshots the result once per ISO week; the API and the digest both read it.
"""
from __future__ import annotations

import html as html_lib
import json
import math
from datetime import date, datetime, timedelta, timezone
from typing import Any, Dict, List, Optional, Tuple

from sqlalchemy import select, text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import settings
from app.models.db_models import AsianStockCache, Company, PeValueDigest, User
from app.services.exchange_rate_service import get_usd_exchange_rate
from app.services.mailer_service import send_email
from app.services.peer_universe import sector_label

PE_MIN = 0.0  # exclusive: a zero or negative P/E is not a cheap multiple
PE_MAX = 3.0  # exclusive
DEBT_TO_EQUITY_MAX = 0.5
SIZE_FLOOR = {"US": 50e6, "HK": 200e6, "CN": 200e6}
SIZE_CURRENCY = {"US": "USD", "HK": "HKD", "CN": "CNY"}
MARKET_LABEL = {"US": "US", "HK": "Hong Kong", "CN": "China"}
FINANCIAL_BUCKETS = {"banking", "insurance", "bank", "financial", "financials"}
CAVEAT = (
    "Cheap is not the same as mispriced. A low P/E often means the market expects "
    "earnings to fall, the balance sheet is weaker than it looks, or the reported "
    "profit is not repeatable. Screen rows are starting points for research, not ideas."
)
DISCLAIMER = "Informational purposes only — not investment advice."


# --------------------------------------------------------------------------- #
# cached universe
# --------------------------------------------------------------------------- #
async def _usd_rate(currency: str) -> Optional[float]:
    if currency == "USD":
        return 1.0
    try:
        return await get_usd_exchange_rate(datetime.now(timezone.utc).date().isoformat(), currency)
    except Exception:
        return None


def _num(value: Any) -> Optional[float]:
    try:
        number = float(value)
    except (TypeError, ValueError):
        return None
    return number if math.isfinite(number) else None


def _latest_year(series: Any) -> Tuple[Optional[int], Optional[float]]:
    if not isinstance(series, dict) or not series:
        return None, None
    pairs = []
    for key, value in series.items():
        try:
            pairs.append((int(key), _num(value)))
        except (TypeError, ValueError):
            continue
    if not pairs:
        return None, None
    year, value = max(pairs, key=lambda pair: pair[0])
    return year, value


def _market_for(ticker: str, exchange: Optional[str]) -> Optional[str]:
    upper = (ticker or "").upper()
    if upper.endswith(".HK"):
        return "HK"
    if upper.endswith(".SS") or upper.endswith(".SZ"):
        return "CN"
    text_value = (exchange or "").lower()
    if "hong" in text_value or "hkex" in text_value or text_value == "hkg":
        return "HK"
    if "shanghai" in text_value or "shenzhen" in text_value:
        return "CN"
    return None


def _company_sectors(companies: List[Company]) -> Dict[str, Dict[str, str]]:
    out: Dict[str, Dict[str, str]] = {}
    for company in companies:
        if not company.ticker:
            continue
        bucket = (company.sector_bucket or "regular").lower()
        out[company.ticker.upper()] = {
            "bucket": bucket,
            "label": sector_label(sic=company.sic, sector_bucket=bucket),
        }
    return out


async def _value_screen_rows(session: AsyncSession) -> List[Dict[str, Any]]:
    query = text(
        """
        SELECT ticker, name, market, exchange, currency, price, pe, market_cap,
               total_debt, equity, screened_at
        FROM value_screen_results
        """
    )
    try:
        async with session.begin_nested():
            result = await session.execute(query)
            return [dict(row) for row in result.mappings().all()]
    except Exception:
        return []


async def _asian_rows(session: AsyncSession) -> List[AsianStockCache]:
    try:
        result = await session.execute(select(AsianStockCache))
        return list(result.scalars().all())
    except Exception:
        return []


# --------------------------------------------------------------------------- #
# screen
# --------------------------------------------------------------------------- #
async def _candidates(session: AsyncSession) -> Tuple[List[Dict[str, Any]], Dict[str, int]]:
    companies = (await session.execute(select(Company))).scalars().all()
    sectors = _company_sectors(list(companies))
    rows: Dict[str, Dict[str, Any]] = {}
    stats = {"raw_listings": 0, "financials": 0, "leverage_unknown": 0, "missing_quote": 0}
    fx: Dict[str, Optional[float]] = {}

    async def rate(currency: str) -> Optional[float]:
        if currency not in fx:
            fx[currency] = await _usd_rate(currency)
        return fx[currency]

    # 1) Cached quotes with a full debt figure (all three markets).
    for row in await _value_screen_rows(session):
        stats["raw_listings"] += 1
        ticker = str(row.get("ticker") or "").upper()
        market = str(row.get("market") or _market_for(ticker, row.get("exchange")) or "").upper()
        price = _num(row.get("price"))
        pe = _num(row.get("pe"))
        market_cap = _num(row.get("market_cap"))
        if not ticker or market not in SIZE_FLOOR or not price or price <= 0 or not pe or not market_cap:
            stats["missing_quote"] += 1
            continue
        if market_cap < SIZE_FLOOR[market]:
            continue
        sector = sectors.get(ticker, {})
        if sector.get("bucket") in FINANCIAL_BUCKETS:
            stats["financials"] += 1
            continue
        equity = _num(row.get("equity"))
        debt = _num(row.get("total_debt"))
        if equity is None or equity <= 0 or debt is None:
            stats["leverage_unknown"] += 1
            continue
        rows[ticker] = {
            "ticker": ticker,
            "name": row.get("name") or ticker,
            "market": market,
            "exchange": row.get("exchange") or market,
            "sector": sector.get("label") or "Industrials",
            "currency": row.get("currency") or SIZE_CURRENCY[market],
            "price": price,
            "market_cap": market_cap,
            "pe": pe,
            "eps": price / pe if pe else None,
            "debt_to_equity": debt / equity,
            "leverage_basis": "total debt",
            "screened_at": row.get("screened_at"),
        }

    # 2) Cached HK/China statements. Only long-term debt is stored, so the note
    #    says so instead of pretending it is total debt.
    for cached in await _asian_rows(session):
        stats["raw_listings"] += 1
        ticker = str(cached.ticker or "").upper()
        if ticker in rows:
            continue
        market = _market_for(ticker, cached.exchange)
        if market not in SIZE_FLOOR:
            continue
        try:
            payload = json.loads(cached.financial_data) if cached.financial_data else {}
        except (TypeError, ValueError):
            payload = {}
        if not isinstance(payload, dict):
            payload = {}
        metrics = payload.get("metrics") or {}
        _, net_profit = _latest_year(metrics.get("net_profit"))
        _, shares = _latest_year(metrics.get("shares_outstanding"))
        _, equity = _latest_year(metrics.get("stockholders_equity"))
        _, long_term_debt = _latest_year(metrics.get("long_term_debt"))
        _, eps_reported = _latest_year(metrics.get("eps_diluted"))
        price = None
        market_cap = _num(cached.market_cap)
        if market_cap and shares and shares > 0:
            price = market_cap / (shares * 1e6)
        if not price or price <= 0 or not market_cap or market_cap < SIZE_FLOOR[market]:
            stats["missing_quote"] += 1
            continue
        bucket = str(payload.get("sector") or sectors.get(ticker, {}).get("bucket") or "").lower()
        if bucket in FINANCIAL_BUCKETS or any(token in (cached.name or "").lower() for token in ("bank", "insur")):
            stats["financials"] += 1
            continue
        if not net_profit or net_profit <= 0 or not shares or shares <= 0:
            continue
        if equity is None or equity <= 0:
            stats["leverage_unknown"] += 1
            continue

        reporting = str(payload.get("reporting_currency") or cached.currency or market)
        trading = str(cached.currency or reporting)
        reporting_rate = await rate(reporting)
        trading_rate = await rate(trading)
        if reporting == trading or not reporting_rate or not trading_rate:
            conversion = 1.0
        else:
            conversion = reporting_rate / trading_rate

        profit_trading = net_profit * conversion
        eps = (eps_reported * conversion) if eps_reported else (profit_trading / shares)
        pe = price / eps if eps and eps > 0 else None
        if not pe:
            continue
        debt = long_term_debt
        if debt is None:
            # No debt line at all: there is no honest leverage verdict to show.
            stats["leverage_unknown"] += 1
            continue
        debt_to_equity = debt / equity

        rows[ticker] = {
            "ticker": ticker,
            "name": cached.name or ticker,
            "market": market,
            "exchange": cached.exchange or market,
            "sector": sector_label(sector_bucket=bucket or "industrial"),
            "currency": trading,
            "price": price,
            "market_cap": market_cap,
            "pe": pe,
            "eps": eps,
            "debt_to_equity": debt_to_equity,
            "leverage_basis": "long-term debt" if debt is not None else "market-cap fallback",
            "screened_at": cached.cached_at,
        }

    return list(rows.values()), stats


async def compute_screen(session: AsyncSession) -> Dict[str, Any]:
    screened_at = datetime.now(timezone.utc).replace(tzinfo=None)
    candidates, stats = await _candidates(session)
    results: List[Dict[str, Any]] = []
    for row in candidates:
        pe = _num(row.get("pe"))
        debt_to_equity = _num(row.get("debt_to_equity"))
        if pe is None or not (PE_MIN < pe < PE_MAX):
            continue
        if debt_to_equity is None or debt_to_equity > DEBT_TO_EQUITY_MAX:
            continue
        if not row.get("price") or row["price"] <= 0:
            continue
        if debt_to_equity <= 0:
            note = "debt-free" if row["leverage_basis"] == "total debt" else "no long-term debt"
        else:
            prefix = "D/E" if row["leverage_basis"] == "total debt" else "LTD/E"
            note = f"{prefix} {debt_to_equity:.2f}"
        results.append(
            {
                "ticker": row["ticker"],
                "name": row["name"],
                "exchange": row["exchange"],
                "market": row["market"],
                "sector": row["sector"],
                "currency": row["currency"],
                "price": round(row["price"], 3),
                "market_cap": round(row["market_cap"], 0),
                "pe": round(pe, 2),
                "eps": round(row["eps"], 3) if row.get("eps") is not None else None,
                "debt_to_equity": round(debt_to_equity, 3),
                "note": note,
            }
        )
    results.sort(key=lambda item: (item["pe"], item["ticker"]))
    counts: Dict[str, int] = {}
    for item in results:
        counts[item["market"]] = counts.get(item["market"], 0) + 1
    return {
        "results": results,
        "screened_at": screened_at.isoformat() + "Z",
        "universe_size": len(candidates),
        "market_counts": counts,
        "criteria": {
            "pe_min_exclusive": PE_MIN,
            "pe_max_exclusive": PE_MAX,
            "max_debt_to_equity": DEBT_TO_EQUITY_MAX,
            "size_floor": {market: int(value) for market, value in SIZE_FLOOR.items()},
            "excludes_financials": True,
        },
        "excluded": {
            "financials": stats["financials"],
            "leverage_unknown": stats["leverage_unknown"],
        },
        "caveat": CAVEAT,
        "disclaimer": DISCLAIMER,
    }


# --------------------------------------------------------------------------- #
# weekly digest
# --------------------------------------------------------------------------- #
def week_key(day: Optional[date] = None) -> str:
    target = day or datetime.now(timezone.utc).date()
    iso = target.isocalendar()
    return f"{iso.year}-W{iso.week:02d}"


def week_bounds(key: str) -> Tuple[date, date]:
    year_text, week_text = key.split("-W")
    monday = date.fromisocalendar(int(year_text), int(week_text), 1)
    return monday, monday + timedelta(days=6)


def _digest_html(payload: Dict[str, Any]) -> str:
    rows = payload.get("results") or []
    body_rows = []
    for row in rows:
        body_rows.append(
            "<tr>"
            f"<td style=\"padding:8px 10px;border-bottom:1px solid #d8d1c3;font-family:'Courier New',monospace;\">{html_lib.escape(str(row.get('ticker')))}</td>"
            f"<td style=\"padding:8px 10px;border-bottom:1px solid #d8d1c3;\">{html_lib.escape(str(row.get('name')))}</td>"
            f"<td style=\"padding:8px 10px;border-bottom:1px solid #d8d1c3;\">{html_lib.escape(MARKET_LABEL.get(row.get('market'), str(row.get('market'))))}</td>"
            f"<td style=\"padding:8px 10px;border-bottom:1px solid #d8d1c3;\">{html_lib.escape(str(row.get('sector')))}</td>"
            f"<td style=\"padding:8px 10px;border-bottom:1px solid #d8d1c3;text-align:right;\">{row.get('pe')}</td>"
            f"<td style=\"padding:8px 10px;border-bottom:1px solid #d8d1c3;\">{html_lib.escape(str(row.get('note') or ''))}</td>"
            "</tr>"
        )
    if not body_rows:
        body_rows.append(
            "<tr><td colspan=\"6\" style=\"padding:18px 10px;color:#6b6459;text-align:center;\">"
            "No name passed the screen this week.</td></tr>"
        )
    return f"""<!doctype html>
<html><body style="margin:0;padding:24px;background:#f4f1e8;font-family:'Courier New',Courier,monospace;color:#1b1917;">
  <div style="max-width:720px;margin:0 auto;background:#faf7ef;border:1px solid #cfc8bb;border-radius:14px;padding:26px;">
    <div style="font-size:12px;letter-spacing:.18em;text-transform:uppercase;color:#14324d;">COMLB · Weekly value screen</div>
    <h1 style="font-size:22px;margin:10px 0 6px;">P/E under 3, {html_lib.escape(payload.get('week'))}</h1>
    <p style="font-size:13px;color:#4c4740;margin:0 0 18px;">
      {len(rows)} name(s) from {payload.get('universe_size', 0)} cached listings in the US, Hong Kong and China.
      Week of {html_lib.escape(payload.get('week_start'))} to {html_lib.escape(payload.get('week_end'))}.
      Banks and insurers are excluded from the leverage test.
    </p>
    <table style="width:100%;border-collapse:collapse;font-size:13px;">
      <thead><tr style="background:#efe9db;text-align:left;">
        <th style="padding:8px 10px;">Ticker</th><th style="padding:8px 10px;">Name</th>
        <th style="padding:8px 10px;">Market</th><th style="padding:8px 10px;">Sector</th>
        <th style="padding:8px 10px;text-align:right;">P/E</th><th style="padding:8px 10px;">Leverage</th>
      </tr></thead>
      <tbody>{''.join(body_rows)}</tbody>
    </table>
    <p style="font-size:12px;line-height:1.6;color:#4c4740;margin:18px 0 8px;">{html_lib.escape(CAVEAT)}</p>
    <p style="font-size:12px;color:#6b6459;margin:0;">{html_lib.escape(DISCLAIMER)}</p>
  </div>
</body></html>"""


def _text_summary(payload: Dict[str, Any]) -> str:
    lines = [
        f"COMLB weekly value screen — {payload.get('week')}",
        f"{len(payload.get('results') or [])} name(s) with P/E under 3 and debt/equity at or below 0.5.",
        "",
    ]
    for row in payload.get("results") or []:
        lines.append(f"{row.get('ticker')} {row.get('name')} — P/E {row.get('pe')}, {row.get('note')}")
    lines += ["", CAVEAT, DISCLAIMER]
    return "\n".join(lines)


async def get_digest(session: AsyncSession, week: Optional[str] = None) -> Optional[PeValueDigest]:
    key = week or week_key()
    return await session.scalar(select(PeValueDigest).where(PeValueDigest.week == key))


async def ensure_digest(session: AsyncSession, week: Optional[str] = None) -> Optional[PeValueDigest]:
    key = week or week_key()
    existing = await get_digest(session, key)
    if existing is not None:
        return existing
    if key != week_key():
        return None
    screen = await compute_screen(session)
    start, end = week_bounds(key)
    payload = {
        "week": key,
        "week_start": start.isoformat(),
        "week_end": end.isoformat(),
        "generated_at": datetime.now(timezone.utc).replace(tzinfo=None).isoformat() + "Z",
        "criteria": screen["criteria"],
        "universe_size": screen["universe_size"],
        "results": screen["results"],
        "caveat": CAVEAT,
        "disclaimer": DISCLAIMER,
    }
    row = PeValueDigest(
        week=key,
        payload=json.dumps(payload, ensure_ascii=False),
        html=_digest_html(payload),
        item_count=len(payload["results"]),
    )
    session.add(row)
    try:
        await session.commit()
    except IntegrityError:
        await session.rollback()
        return await get_digest(session, key)
    await session.refresh(row)
    return row


def digest_payload(row: PeValueDigest) -> Dict[str, Any]:
    try:
        return json.loads(row.payload)
    except (TypeError, ValueError):
        return {"week": row.week, "results": [], "universe_size": 0}


async def send_digest(session: AsyncSession, row: PeValueDigest) -> Dict[str, Any]:
    payload = digest_payload(row)
    subject = f"COMLB weekly value screen — {row.week} ({row.item_count} names under 3× earnings)"
    text_body = _text_summary(payload)
    mode = (settings.mailer or "dryrun").strip().lower()
    users = (await session.execute(select(User).where(User.is_active.is_(True)))).scalars().all()
    delivered: List[Dict[str, Any]] = []
    if mode == "dryrun":
        # Store a preview .eml and log it; never contact a mail provider.
        result = send_email("digest-preview@localhost", subject, row.html, text_body)
        delivered.append({"to": "digest-preview@localhost", **result})
    else:
        for user in users:
            delivered.append({"to": user.email, **send_email(user.email, subject, row.html, text_body)})
    row.sent_at = datetime.now(timezone.utc).replace(tzinfo=None)
    row.send_mode = mode
    row.send_detail = json.dumps(delivered)[:4000]
    await session.commit()
    return {
        "mode": mode,
        "recipients": len(delivered),
        "sent": sum(1 for item in delivered if item.get("ok")),
        "detail": delivered,
    }
