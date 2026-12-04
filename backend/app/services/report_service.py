"""Assemble the 1-page equity report payload.

Pure functions only: statement series come from SEC EDGAR / AKShare caches and quote
data from ``market_data_service``. Nothing here performs network calls, which keeps
the logic testable and the endpoint cheap.

Conventions
-----------
* Statement series are in the *reporting* currency, in millions (except per-share
  values, which are currency-per-share).
* Quote values are in the *trading* currency.
* ``fx_to_trading`` is "units of trading currency per 1 unit of reporting currency"
  (e.g. 1 CNY = 1.08 HKD -> 1.08). ``None`` means the cross rate is unavailable;
  cross-currency ratios are then returned as null instead of mixing currencies.
* Percentages (growth, margins, yields, payout) are expressed as percent numbers.
"""
from __future__ import annotations

from app.services.peer_universe import all_universe_by_ticker, sector_label as _sector_label
from app.services.company_story_service import get_company_story

from datetime import datetime, timezone
from typing import Any, Dict, List, Optional, Sequence

REPORT_YEARS = 10
PROJECTION_YEARS = 3
RISK_FREE_HURDLE = 0.09
TERMINAL_GROWTH_US = 0.03
TERMINAL_GROWTH_ASIA = 0.04
DEFAULT_PAYOUT = 0.30

RATING_LABELS = {
    1: "Top Pick",
    2: "Attractive",
    3: "Neutral",
    4: "Cautious",
    5: "Avoid",
}


# --------------------------------------------------------------------------- #
# small numeric helpers
# --------------------------------------------------------------------------- #
def _f(value: Any) -> Optional[float]:
    try:
        v = float(value)
    except (TypeError, ValueError):
        return None
    if v != v:  # NaN
        return None
    return v


def _div(num: Optional[float], den: Optional[float], scale: float = 1.0) -> Optional[float]:
    if num is None or den is None or den == 0:
        return None
    return (num / den) * scale


def _pct(num: Optional[float], den: Optional[float], scale: float = 100.0) -> Optional[float]:
    v = _div(num, den, scale)
    return round(v, 2) if v is not None else None


def _cagr(values: Sequence[Optional[float]], periods: int) -> Optional[float]:
    """Geometric CAGR in percent; requires positive start and end values."""
    if periods <= 0 or len(values) <= periods:
        return None
    end = _f(values[-1])
    start = _f(values[-1 - periods])
    if end is None or start is None or end <= 0 or start <= 0:
        return None
    return round(((end / start) ** (1.0 / periods) - 1.0) * 100.0, 2)


def _yoy(values: Sequence[Optional[float]]) -> Optional[float]:
    if len(values) < 2:
        return None
    end = _f(values[-1])
    start = _f(values[-2])
    if end is None or start is None or start <= 0 or end <= 0:
        return None
    return round((end / start - 1.0) * 100.0, 2)


def _latest(values: Sequence[Optional[float]]) -> Optional[float]:
    for v in reversed(values):
        f = _f(v)
        if f is not None:
            return f
    return None


def _round_series(values: Sequence[Optional[float]], digits: int = 4) -> List[Optional[float]]:
    out: List[Optional[float]] = []
    for v in values:
        f = _f(v)
        out.append(round(f, digits) if f is not None else None)
    return out


# --------------------------------------------------------------------------- #
# alignment / trimming
# --------------------------------------------------------------------------- #
def _trim_to_data(years: List[int], series: Dict[str, List[Optional[float]]]) -> tuple:
    """Drop trailing years that only contain padding (no revenue and no net income)."""
    if not years:
        return years, series
    rev = series.get("revenue") or []
    ni = series.get("net_income") or []
    last = -1
    for i in range(len(years)):
        r = rev[i] if i < len(rev) else None
        n = ni[i] if i < len(ni) else None
        if r is not None or n is not None:
            last = i
    if last < 0:
        return years, series
    years = years[: last + 1]
    return years, {k: list(v)[: last + 1] for k, v in series.items()}


def _pad_series(series: Dict[str, List[Optional[float]]], n: int) -> Dict[str, List[Optional[float]]]:
    out = {}
    for key, values in series.items():
        vals = list(values)[:n]
        if len(vals) < n:
            vals.extend([None] * (n - len(vals)))
        out[key] = vals
    return out


# --------------------------------------------------------------------------- #
# rating / projections
# --------------------------------------------------------------------------- #
def _rating_from_tsr(tsr: Optional[float]) -> tuple:
    """Map annualized total return (fraction) to our own 1-5 scale."""
    if tsr is None:
        return None, "Not rated"
    if tsr >= 0.15:
        return 1, RATING_LABELS[1]
    if tsr >= 0.10:
        return 2, RATING_LABELS[2]
    if tsr >= 0.05:
        return 3, RATING_LABELS[3]
    if tsr >= 0.0:
        return 4, RATING_LABELS[4]
    return 5, RATING_LABELS[5]


def _compute_projection(
    *,
    eps0: Optional[float],
    dps0: Optional[float],
    payout: Optional[float],
    price_trade: Optional[float],
    fx_to_trading: Optional[float],
    g_hist_pct: Optional[float],
    is_asia: bool,
    years_available: int,
    basis_year: int,
) -> Dict[str, Any]:
    notes: List[str] = []
    payout_used = payout
    payout_assumed = False
    if payout_used is None or payout_used < 0 or payout_used > 1:
        payout_used = DEFAULT_PAYOUT
        payout_assumed = True
        notes.append("30% payout assumed (dividend history unavailable or payout > 100%).")

    g_hist = (g_hist_pct / 100.0) if g_hist_pct is not None else None
    if g_hist is None:
        g_hist = 0.0
        notes.append("Historical EPS growth unavailable; projection uses 0% growth.")

    cap = 0.25 if is_asia else 0.20
    floor = -0.05
    growth = {
        "bear": max(floor, min(cap, 0.5 * g_hist)),
        "base": max(floor, min(cap, 0.75 * g_hist)),
        "bull": max(floor, min(cap, 1.0 * g_hist)),
    }

    g_term = TERMINAL_GROWTH_ASIA if is_asia else TERMINAL_GROWTH_US
    pe_fair = payout_used * (1.0 + g_term) / (RISK_FREE_HURDLE - g_term)
    pe_fair = max(6.0, min(30.0, pe_fair))
    pe_low = pe_fair * 0.85
    pe_high = pe_fair * 1.15

    def project_one(g: float) -> Dict[str, Any]:
        if eps0 is None or eps0 <= 0:
            return {"eps": None, "dps": None, "price": None, "tsr": None, "dps_cum": None}
        eps_t = eps0 * ((1.0 + g) ** PROJECTION_YEARS)
        dps_cum = 0.0
        if dps0 is not None and dps0 >= 0:
            for t in range(1, PROJECTION_YEARS + 1):
                dps_cum += dps0 * ((1.0 + g) ** t)
        return {
            "eps": round(eps_t, 4),
            "dps": round(dps_cum, 4),
            "price": None,  # filled per PE band below
            "dps_cum": dps_cum,
        }

    scenarios: Dict[str, Any] = {}
    for name, g in growth.items():
        base = project_one(g)
        base["growth_pct"] = round(g * 100.0, 2)
        scenarios[name] = base

    def target_price(eps_t: Optional[float], pe: float) -> Optional[float]:
        if eps_t is None:
            return None
        rep = eps_t * pe
        if fx_to_trading is None:
            return None
        return round(rep * fx_to_trading, 2)

    low = target_price(scenarios["bear"]["eps"], pe_low)
    mid = target_price(scenarios["base"]["eps"], pe_fair)
    high = target_price(scenarios["bull"]["eps"], pe_high)
    for key, price in (("bear", low), ("base", mid), ("bull", high)):
        scenarios[key]["price"] = price

    tsr = None
    if price_trade and price_trade > 0 and mid is not None:
        dividends = scenarios["base"]["dps_cum"] or 0.0
        dividends_trade = dividends * (fx_to_trading or 0.0)
        total = (mid + dividends_trade) / price_trade
        if total > 0:
            tsr = round((total ** (1.0 / PROJECTION_YEARS) - 1.0) * 100.0, 2)
    scenarios["base"]["tsr_pct"] = tsr

    rating_reason = None
    if eps0 is None or eps0 <= 0:
        rating_reason = "EPS is zero or negative."
    elif years_available < 5:
        rating_reason = "Less than 5 years of statement history."
    elif payout is not None and payout > 1.0:
        rating_reason = "Payout ratio above 100%."
    elif mid is None or tsr is None:
        rating_reason = "Price, FX or projection inputs unavailable."

    rating, rating_label = (None, "Not rated") if rating_reason else _rating_from_tsr(tsr / 100.0)
    if rating_reason:
        notes.append(f"Rating suppressed: {rating_reason}")

    confidence = "low"
    if not rating_reason and years_available >= 10 and dps0 is not None:
        confidence = "high"
    elif not rating_reason and years_available >= 5:
        confidence = "medium"

    eps_rows = []
    for t in range(1, PROJECTION_YEARS + 1):
        g = growth["base"]
        eps_t = eps0 * ((1.0 + g) ** t) if eps0 and eps0 > 0 else None
        dps_t = dps0 * ((1.0 + g) ** t) if dps0 is not None else None
        eps_rows.append(
            {
                "year": basis_year + t,
                "eps": round(eps_t, 4) if eps_t is not None else None,
                "dps": round(dps_t, 4) if dps_t is not None else None,
                "pe": round(pe_fair, 1),
                "price": (
                    round(eps_t * pe_fair * fx_to_trading, 2)
                    if eps_t is not None and fx_to_trading is not None
                    else None
                ),
            }
        )

    return {
        "assumptions": {
            "growth_pct": {"bear": round(growth["bear"] * 100, 2), "base": round(growth["base"] * 100, 2), "bull": round(growth["bull"] * 100, 2)},
            "payout_used_pct": round(payout_used * 100, 2),
            "payout_assumed": payout_assumed,
            "pe_fair": round(pe_fair, 2),
            "pe_band": [round(pe_low, 2), round(pe_high, 2)],
            "discount_rate_pct": RISK_FREE_HURDLE * 100,
            "terminal_growth_pct": g_term * 100,
            "horizon_years": PROJECTION_YEARS,
        },
        "scenarios": scenarios,
        "years": eps_rows,
        "target": {
            "low": low,
            "mid": mid,
            "high": high,
            "annualized_return_pct": tsr,
            "rating": rating,
            "rating_label": rating_label,
            "rating_reason": rating_reason,
            "confidence": confidence,
        },
        "notes": notes,
    }


# --------------------------------------------------------------------------- #
# main builder
# --------------------------------------------------------------------------- #
def build_report(
    *,
    ticker: str,
    name: str,
    exchange: str,
    sector: str,
    sector_label: Optional[str] = None,
    source: str,
    fiscal_years: List[int],
    series: Dict[str, List[Optional[float]]],
    quote: Dict[str, Any],
    trading_currency: str,
    reporting_currency: str,
    fx_to_trading: Optional[float],
    business_summary: Optional[str] = None,
    industry: Optional[str] = None,
    website: Optional[str] = None,
    employees: Optional[int] = None,
    sic: Optional[str] = None,
    year_is_annual: Optional[List[bool]] = None,
    extra_notes: Optional[List[str]] = None,
) -> Dict[str, Any]:
    n = len(fiscal_years)
    series = _pad_series({k: list(v) for k, v in series.items()}, n)
    years, series = _trim_to_data(list(fiscal_years), series)
    n = len(years)

    if year_is_annual is not None:
        year_is_annual = list(year_is_annual)[:n]
    else:
        year_is_annual = [True] * n

    # Interim-only periods are shown as n/a rather than interpolated.
    for key in series:
        for i, annual in enumerate(year_is_annual):
            if not annual:
                series[key][i] = None

    is_asia = trading_currency != "USD" or reporting_currency not in ("USD", None)
    years_available = sum(
        1 for i in range(n) if series.get("revenue", [None] * n)[i] is not None
    )
    if years_available == 0:
        years_available = sum(1 for i in range(n) if series.get("net_income", [None] * n)[i] is not None)

    # FX cross-rate: 1 reporting unit -> fx_to_trading trading units.
    fx_ok = fx_to_trading is not None
    same_currency = trading_currency == reporting_currency

    def to_reporting(value: Optional[float], *, is_money: bool = True) -> Optional[float]:
        """Convert a trading-currency amount into reporting currency."""
        if value is None:
            return None
        if fx_to_trading is None:
            return value if same_currency else None
        return value / fx_to_trading

    # ---- per-share series ------------------------------------------------ #
    shares_m = series.get("shares", [None] * n)
    net_income = series.get("net_income", [None] * n)
    revenue = series.get("revenue", [None] * n)
    equity = series.get("equity", [None] * n)
    cfo = series.get("cfo", [None] * n)
    eps = series.get("eps", [None] * n)
    dps = series.get("dps", [None] * n)
    dps_trading = series.get("dps_trading", [None] * n)
    if any(v is not None for v in dps_trading):
        converted = []
        for v in dps_trading:
            if v is None:
                converted.append(None)
            elif fx_to_trading:
                converted.append(round(v / fx_to_trading, 4))
            else:
                converted.append(v if same_currency else None)
        dps = converted

    per_share = {"eps": [], "dps": [], "bvps": [], "sales_ps": [], "cfps": []}
    shares_abs: List[Optional[float]] = []
    # Legacy cached rows can lack statement share counts entirely. Fall back to
    # the current count implied by market cap / price so EPS and ratios still work.
    estimated_shares = None
    if not any(_f(v) is not None for v in shares_m):
        fallback_price = _f(quote.get("price"))
        fallback_mcap = _f(quote.get("market_cap"))
        if fallback_price and fallback_price > 0 and fallback_mcap and fallback_mcap > 0:
            estimated_shares = fallback_mcap / fallback_price
    for i in range(n):
        sh = _f(shares_m[i])
        sh_abs = sh * 1_000_000 if sh is not None and sh > 0 else estimated_shares
        shares_abs.append(sh_abs)

        e = _f(eps[i])
        if e is None and net_income[i] is not None and sh_abs:
            e = net_income[i] * 1_000_000 / sh_abs
        per_share["eps"].append(round(e, 4) if e is not None else None)
        per_share["dps"].append(round(_f(dps[i]), 4) if _f(dps[i]) is not None else None)
        per_share["bvps"].append(
            round(equity[i] * 1_000_000 / sh_abs, 4)
            if equity[i] is not None and sh_abs else None
        )
        per_share["sales_ps"].append(
            round(revenue[i] * 1_000_000 / sh_abs, 4)
            if revenue[i] is not None and sh_abs else None
        )
        per_share["cfps"].append(
            round(cfo[i] * 1_000_000 / sh_abs, 4)
            if cfo[i] is not None and sh_abs else None
        )

    # ---- ratios ---------------------------------------------------------- #
    op_income = series.get("operating_income", [None] * n)
    tax_rate = series.get("tax_rate", [None] * n)
    debt = series.get("total_debt", [None] * n)
    ratios = {"operating_margin": [], "net_margin": [], "roe": [], "roic": [], "debt_equity": [], "payout": []}
    for i in range(n):
        rev = _f(revenue[i])
        oi = _f(op_income[i])
        ni = _f(net_income[i])
        eq = _f(equity[i])
        dt = _f(debt[i])
        tax = _f(tax_rate[i])
        ratios["operating_margin"].append(_pct(oi, rev))
        ratios["net_margin"].append(_pct(ni, rev))
        ratios["roe"].append(_pct(ni, eq))
        if sector == "industrial" and oi is not None and eq is not None:
            nopat = oi * (1 - (tax / 100.0 if tax is not None else 0.21))
            ratios["roic"].append(_pct(nopat, (eq + (dt or 0))))
        else:
            ratios["roic"].append(None)
        ratios["debt_equity"].append(_pct(dt, eq))
        e = per_share["eps"][i]
        d = per_share["dps"][i]
        ratios["payout"].append(_pct(d, e) if e and e > 0 and d is not None else None)

    # ---- fcf ------------------------------------------------------------- #
    capex = series.get("capex", [None] * n)
    fcf = [
        round(cfo[i] - capex[i], 2) if cfo[i] is not None and capex[i] is not None else None
        for i in range(n)
    ]

    # ---- growth ---------------------------------------------------------- #
    def growth_block(values: Sequence[Optional[float]]) -> Dict[str, Optional[float]]:
        return {
            "y1": _yoy(values),
            "y3": _cagr(values, 3),
            "y5": _cagr(values, 5),
            "y10": _cagr(values, 10),
        }

    growth = {
        "eps": growth_block(per_share["eps"]),
        "revenue": growth_block(revenue),
        "dps": growth_block(per_share["dps"]),
        "book": growth_block(per_share["bvps"]),
        "net_income": growth_block(net_income),
        "method": "geometric CAGR; positive endpoints required, otherwise null",
    }

    # ---- valuation ------------------------------------------------------- #
    price_trade = _f(quote.get("price"))
    mc_trade = _f(quote.get("market_cap"))
    shares_current = _f(quote.get("shares_outstanding"))
    if shares_current is None and shares_abs and shares_abs[-1]:
        shares_current = shares_abs[-1]
    if mc_trade is None and price_trade is not None and shares_current:
        mc_trade = price_trade * shares_current
    mc_rep = to_reporting(mc_trade)
    price_rep = to_reporting(price_trade)
    latest_eps = per_share["eps"][-1] if n else None
    eps_ttm = latest_eps
    quote_eps = _f(quote.get("trailing_eps"))
    if quote_eps is not None:
        # Yahoo reports trailing EPS in the trading currency; convert it before
        # comparing with a reporting-currency price.
        if same_currency:
            eps_ttm = quote_eps
        elif fx_to_trading:
            eps_ttm = quote_eps / fx_to_trading
    ni_latest = _f(net_income[-1]) if n else None
    rev_latest = _f(revenue[-1]) if n else None
    eq_latest = _f(equity[-1]) if n else None
    dps_latest = per_share["dps"][-1] if n else None
    bvps_latest = per_share["bvps"][-1] if n else None

    pe = None
    if price_rep is not None and eps_ttm is not None and eps_ttm > 0:
        pe = round(price_rep / eps_ttm, 2)
    elif mc_rep is not None and ni_latest is not None and ni_latest > 0:
        pe = round(mc_rep / (ni_latest * 1_000_000), 2)

    pb = round(mc_rep / (eq_latest * 1_000_000), 2) if mc_rep is not None and eq_latest and eq_latest > 0 else None
    ps = round(mc_rep / (rev_latest * 1_000_000), 2) if mc_rep is not None and rev_latest and rev_latest > 0 else None
    earnings_yield = round(100.0 / pe, 2) if pe and pe > 0 else None

    dividend_yield = _f(quote.get("dividend_yield"))
    if dividend_yield is not None:
        dividend_yield = round(dividend_yield * 100.0, 2)
    elif dps_latest is not None and price_rep:
        dividend_yield = round(dps_latest / price_rep * 100.0, 2)

    # Payout uses the latest fiscal year; this also feeds the rating guard.
    payout_latest = ratios["payout"][-1] if n and ratios["payout"][-1] is not None else None
    payout_frac = payout_latest / 100.0 if payout_latest is not None else None

    g_eps5 = growth["eps"]["y5"]
    g_hist_pct = g_eps5 if g_eps5 is not None else growth["revenue"]["y5"]

    projection = _compute_projection(
        eps0=eps_ttm if eps_ttm is not None else latest_eps,
        dps0=dps_latest,
        payout=payout_frac,
        price_trade=price_trade,
        fx_to_trading=fx_to_trading if fx_ok else (1.0 if same_currency else None),
        g_hist_pct=g_hist_pct,
        is_asia=is_asia,
        years_available=years_available,
        basis_year=years[-1] if years else datetime.now().year,
    )

    # BVPS in trading currency for the snapshot.
    bvps_trade = None
    if bvps_latest is not None and fx_to_trading is not None:
        bvps_trade = round(bvps_latest * fx_to_trading, 4)
    elif bvps_latest is not None and same_currency:
        bvps_trade = bvps_latest

    quote_out = {
        "price": price_trade,
        "currency": trading_currency,
        "market_cap": mc_trade,
        "shares_outstanding": shares_current,
        "eps_ttm": round(eps_ttm, 4) if eps_ttm is not None else None,
        "pe_ttm": pe,
        "dps_ttm": round(dps_latest * fx_to_trading, 4) if dps_latest is not None and fx_to_trading else dps_latest,
        "dividend_yield": dividend_yield,
        "book_value_per_share": bvps_trade,
        "pb": pb,
        "ps": ps,
        "ev_ebitda": None,  # cash balance is not in the current statement set
        "week52_high": _f(quote.get("week52_high")),
        "week52_low": _f(quote.get("week52_low")),
        "beta": _f(quote.get("beta")),
        "as_of": quote.get("as_of") or datetime.now(timezone.utc).isoformat(timespec="seconds"),
    }

    # ---- missing fields -------------------------------------------------- #
    missing: List[str] = []
    missing_reasons: Dict[str, str] = {}

    def mark(field: str, values: Sequence[Optional[float]], reason: str):
        if not any(v is not None for v in values):
            missing.append(field)
            missing_reasons[field] = reason

    mark("price", [price_trade], "Yahoo Finance quote unavailable.")
    mark("market_cap", [mc_trade], "Yahoo Finance quote unavailable.")
    mark("shares_outstanding", [shares_current], "Current share count unavailable; history uses diluted average.")
    mark("eps", per_share["eps"], "Diluted EPS missing from the statement source.")
    mark("dps", per_share["dps"], "No dividend history available.")
    mark("equity", equity, "Shareholders' equity missing from the balance sheet.")
    mark("capex", capex, "Capital expenditure not reported in the available source.")
    mark("cfo", cfo, "Operating cash flow not available.")
    story = get_company_story(ticker, name)
    if not business_summary and story.get("intro"):
        business_summary = story["intro"]
    if not business_summary:
        missing.append("business_summary")
        missing_reasons["business_summary"] = "No business summary in the quote source."
    if not fx_ok and not same_currency:
        missing.append("fx")
        missing_reasons["fx"] = f"FX {reporting_currency}->{trading_currency} unavailable; cross-currency ratios suppressed."
    for extra in extra_notes or []:
        missing_reasons.setdefault("note", extra)
    if projection["target"]["rating_reason"]:
        missing.append("rating")
        missing_reasons["rating"] = projection["target"]["rating_reason"]

    # ---- history slice (last 10 years) ---------------------------------- #
    start = max(0, n - REPORT_YEARS)
    sl = slice(start, n)

    def arr(key: str, source: Optional[Sequence[Optional[float]]] = None) -> List[Optional[float]]:
        values = source if source is not None else series.get(key, [None] * n)
        return _round_series(values[sl])

    history = {
        "fiscal_years": years[sl],
        "per_share": {k: _round_series(v[sl]) for k, v in per_share.items()},
        "income": {
            "revenue": arr("revenue"),
            "operating_income": arr("operating_income"),
            "net_income": arr("net_income"),
            "pretax_income": arr("pretax_income"),
            "tax_rate": arr("tax_rate"),
            "operating_margin": _round_series(ratios["operating_margin"][sl]),
            "net_margin": _round_series(ratios["net_margin"][sl]),
            "interest_expense": arr("interest_expense"),
        },
        "balance": {
            "total_assets": arr("total_assets"),
            "total_debt": arr("total_debt"),
            "equity": arr("equity"),
            "shares_outstanding": arr("shares"),
        },
        "cashflow": {
            "cfo": arr("cfo"),
            "capex": arr("capex"),
            "fcf": _round_series(fcf[sl]),
            "depreciation": arr("depreciation"),
        },
        "ratios": {
            "roe": _round_series(ratios["roe"][sl]),
            "roic": _round_series(ratios["roic"][sl]),
            "debt_equity": _round_series(ratios["debt_equity"][sl]),
            "payout": _round_series(ratios["payout"][sl]),
        },
        "financial": {
            "net_interest_income": arr("net_interest_income"),
            "noninterest_revenue": arr("noninterest_revenue"),
            "noninterest_expense": arr("noninterest_expense"),
            "loans": arr("loans"),
            "loan_loss_provision": arr("loan_loss_provision"),
        },
        "annual_flags": year_is_annual[sl],
    }

    # ---- footnotes ------------------------------------------------------- #
    footnotes: List[str] = []
    if reporting_currency != trading_currency:
        if fx_to_trading:
            footnotes.append(
                f"Statements are in {reporting_currency}; price/market cap are in {trading_currency}. "
                f"FX used: 1 {reporting_currency} = {round(fx_to_trading, 4)} {trading_currency}. "
                "DPS converted at the current cross rate. Exchange rates: Frankfurter / ECB reference rates."
            )
        else:
            footnotes.append(
                f"Statements are in {reporting_currency} but price is in {trading_currency}; "
                "no FX rate was available, so cross-currency multiples are not shown."
            )
    else:
        footnotes.append(f"All figures in {reporting_currency}.")
    if estimated_shares is not None:
        footnotes.append(
            "Statement share counts were unavailable; per-share history uses the current share count "
            "implied by market cap divided by price."
        )
    if sector != "industrial":
        footnotes.append("Financial-sector template: assets, loans and net interest income replace industrial revenue lines where available.")
    if story.get("url"):
        footnotes.append(
            "History & development text is adapted from the published Wikipedia article, licensed under "
            "CC BY-SA 4.0 (creativecommons.org/licenses/by-sa/4.0); contributors are listed in the article "
            "history. Edited by COMLB; milestones are editorial selections, not company guidance."
        )
    else:
        footnotes.append(
            "History & development milestones are summarised from COMLB research notes and the statement record."
        )
    if ticker.upper().endswith((".HK", ".SS", ".SZ")):
        footnotes.append(
            "Fundamentals via AKShare (HKEX/CNINFO/Eastmoney public sources); quote data: Yahoo Finance."
        )
    else:
        footnotes.append("Source: U.S. SEC EDGAR. Quote data: Yahoo Finance.")
    if any(flag is False for flag in year_is_annual):
        footnotes.append("Interim-only periods are shown as n/a and are not interpolated.")
    footnotes.extend(extra_notes or [])

    partial = bool(missing) or not quote.get("ok", False)

    meta = {
        "ticker": ticker,
        "name": name,
        "exchange": exchange,
        "sector": sector,
        "sector_label": sector_label or ("Financials" if sector == "bank" else "Industrials"),
        "sic": sic,
        "fiscal_year_end": None,
        "trading_currency": trading_currency,
        "reporting_currency": reporting_currency,
        "fx_to_trading": round(fx_to_trading, 6) if fx_to_trading is not None else None,
        "as_of": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "quote_as_of": quote_out["as_of"],
        "source": source,
        "years_available": years_available,
        "partial": partial,
        "missing": sorted(set(missing)),
    }

    return {
        "meta": meta,
        "quote": quote_out,
        "history": history,
        "growth": growth,
        "valuation": {
            "pe": pe,
            "earnings_yield": earnings_yield,
            "dividend_yield": dividend_yield,
            "pb": pb,
            "ps": ps,
            "pe_band_model": projection["assumptions"]["pe_band"],
            "pe_band_5y": None,
            "target": projection["target"],
            "scenarios": projection["scenarios"],
            "assumptions": projection["assumptions"],
            "projection_years": projection["years"],
        },
        "business": {
            "summary": business_summary,
            "industry": industry,
            "website": website,
            "employees": employees,
        },
        "story": story,
        "footnotes": footnotes,
        "missing": missing_reasons,
        "missing_fields": sorted(set(missing)),
    }


# --------------------------------------------------------------------------- #
# assembly helpers for the API layer
# --------------------------------------------------------------------------- #
# The statement caches expose a few different key names depending on the source
# (SEC vs. AKShare). Keep the alias list here so the report builder only sees one
# stable series vocabulary.
_METRIC_ALIASES: Dict[str, tuple] = {
    "shares": ("shares_outstanding", "shares_diluted"),
    "revenue": ("revenue", "total_revenue"),
    "net_income": ("net_profit", "net_income"),
    "operating_income": ("operating_income",),
    "pretax_income": ("pretax_income", "income_before_tax"),
    "tax_rate": ("income_tax_rate", "tax_rate"),
    "total_debt": ("long_term_debt", "total_debt"),
    "equity": ("stockholders_equity", "total_equity", "equity"),
    "total_assets": ("total_assets", "assets"),
    "cfo": ("cfo",),
    "capex": ("capex",),
    "eps": ("eps_diluted", "eps"),
    "dps": ("dividends_per_share", "dps"),
    "dps_trading": ("dividends_per_share_trading", "dps_trading"),
    "interest_expense": ("interest_expense",),
    "depreciation": ("depreciation",),
    "net_interest_income": ("net_interest_income",),
    "noninterest_revenue": ("noninterest_revenue",),
    "noninterest_expense": ("noninterest_expense",),
    "loans": ("loans",),
    "loan_loss_provision": ("loan_loss_provision",),
}

# Reverse lookup for legacy cache rows that only stored the display table.
_TABLE_METRIC_NAMES: Dict[str, str] = {
    "Weighted Avg Diluted Shares (M)": "shares_outstanding",
    "Revenue ($M)": "revenue",
    "Operating Margin (%)": "operating_margin",
    "Depreciation ($M)": "depreciation",
    "Net Profit ($M)": "net_profit",
    "Income Tax Rate (%)": "income_tax_rate",
    "Net Profit Margin (%)": "net_profit_margin",
    "Long-Term Debt ($M)": "long_term_debt",
    "Property, Plant & Equipment ($M)": "ppe",
    "Inventory ($M)": "inventory",
    "Return on Capital (%)": "return_on_capital",
    "Total Assets (M)": "total_assets",
    "Loans (M)": "loans",
    "Net Interest Income (M)": "net_interest_income",
    "Noninterest Revenue (M)": "noninterest_revenue",
    "Noninterest Expense (M)": "noninterest_expense",
    "Total Net Profit (M)": "net_profit",
    "Loan Loss Provision (M)": "loan_loss_provision",
    "Long Term Debt (M)": "long_term_debt",
    "Return on Assets (%)": "return_on_assets",
    "Return on Equity (%)": "return_on_equity",
}


def metrics_from_table(rows: Sequence[Dict[str, Any]]) -> Dict[str, Dict[int, Optional[float]]]:
    """Recover a metric map from legacy cached display rows (best effort)."""
    out: Dict[str, Dict[int, Optional[float]]] = {}
    for row in rows or []:
        key = _TABLE_METRIC_NAMES.get(row.get("metric_name"))
        if not key:
            continue
        for item in row.get("values", []):
            year = item.get("year")
            if year is None:
                continue
            out.setdefault(key, {})[int(year)] = _f(item.get("value"))
    return out


def fiscal_years_from_metrics(metrics_map: Dict[str, Dict[Any, Any]], limit: int = 12) -> List[int]:
    """Years that carry statement data, oldest first."""
    years = set()
    for key in ("revenue", "net_profit", "net_income", "total_assets", "net_interest_income"):
        for year in (metrics_map.get(key) or {}).keys():
            try:
                years.add(int(year))
            except (TypeError, ValueError):
                continue
    return sorted(years)[-limit:]


def _metric_value(raw: Dict[Any, Any], year: int) -> Any:
    """Read a metric year that may be keyed by int, str or numpy integer."""
    if year in raw:
        return raw[year]
    return raw.get(str(year))


def series_from_metrics(
    metrics_map: Dict[str, Dict[Any, Any]], fiscal_years: Sequence[int]
) -> Dict[str, List[Optional[float]]]:
    series: Dict[str, List[Optional[float]]] = {}
    for target, aliases in _METRIC_ALIASES.items():
        values: List[Optional[float]] = [None] * len(fiscal_years)
        for alias in aliases:
            raw = metrics_map.get(alias)
            if not raw:
                continue
            candidate = [_f(_metric_value(raw, year)) for year in fiscal_years]
            if any(v is not None for v in candidate):
                values = candidate
                break
        series[target] = values
    return series


def build_us_report(
    *,
    ticker: str,
    name: str,
    exchange: str,
    sector_bucket: str,
    metrics_map: Dict[str, Dict[Any, Any]],
    quote: Dict[str, Any],
    trading_currency: Optional[str] = None,
    reporting_currency: Optional[str] = None,
    fx_to_trading: Optional[float] = None,
    sic: Optional[str] = None,
    extra_notes: Optional[List[str]] = None,
) -> Dict[str, Any]:
    years = fiscal_years_from_metrics(metrics_map)
    series = series_from_metrics(metrics_map, years)
    trading = (trading_currency or quote.get("trading_currency") or "USD").upper()
    reporting = (reporting_currency or quote.get("reporting_currency") or trading).upper()
    return build_report(
        ticker=ticker.upper(),
        name=name,
        exchange=exchange or "US",
        sector="bank" if sector_bucket in ("banking", "insurance") else "industrial",
        sector_label=_sector_label(sic=sic, sector_bucket=sector_bucket),
        source="SEC EDGAR XBRL; quote from Yahoo Finance",
        fiscal_years=years,
        series=series,
        quote=quote,
        trading_currency=trading,
        reporting_currency=reporting,
        fx_to_trading=fx_to_trading if reporting != trading else 1.0,
        business_summary=quote.get("business_summary"),
        industry=quote.get("industry"),
        website=quote.get("website"),
        employees=quote.get("employees"),
        sic=sic,
        extra_notes=extra_notes,
    )


def build_asia_report(
    *,
    ticker: str,
    data: Dict[str, Any],
    quote: Dict[str, Any],
    fx_to_trading: Optional[float] = None,
    extra_notes: Optional[List[str]] = None,
) -> Dict[str, Any]:
    profile = data.get("profile") or {}
    metrics_map = data.get("metrics") or metrics_from_table(data.get("financial_table") or [])
    years = fiscal_years_from_metrics(metrics_map)
    series = series_from_metrics(metrics_map, years)

    merged_quote = dict(quote)
    if not merged_quote.get("market_cap") and data.get("market_cap"):
        merged_quote["market_cap"] = data["market_cap"]

    trading = (profile.get("currency") or quote.get("trading_currency") or "HKD").upper()
    reporting = (data.get("reporting_currency") or quote.get("reporting_currency") or trading).upper()
    universe_entry = all_universe_by_ticker().get((profile.get("ticker") or ticker).upper()) or {}
    sector_bucket = universe_entry.get("group") or data.get("sector") or "industrial"
    extra = list(extra_notes or [])
    if not data.get("metrics") and data.get("financial_table"):
        extra.append(
            "Legacy cached statement rows were used; per-share/equity details may be incomplete. "
            "Re-run the company refresh to populate the full report fields."
        )

    return build_report(
        ticker=(profile.get("ticker") or ticker).upper(),
        name=profile.get("name") or ticker.upper(),
        exchange=profile.get("exchange") or "Asia",
        sector=data.get("sector") or "industrial",
        sector_label=_sector_label(
            industry=data.get("sector"),
            sector_bucket=sector_bucket,
        ),
        source="AKShare/Eastmoney + Yahoo Finance; quote from Yahoo Finance",
        fiscal_years=years,
        series=series,
        quote=merged_quote,
        trading_currency=trading,
        reporting_currency=reporting,
        fx_to_trading=fx_to_trading if reporting != trading else 1.0,
        business_summary=quote.get("business_summary"),
        industry=quote.get("industry"),
        website=quote.get("website"),
        employees=quote.get("employees"),
        year_is_annual=[True] * len(years),
        extra_notes=extra,
    )
