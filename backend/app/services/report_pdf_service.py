"""Render the one-page report to PDF with headless Chromium.

Engines, in order:
1. Playwright (Python) if installed;
2. a local Chromium/Chrome binary (CHROMIUM_BIN or PATH);
3. a minimal built-in PDF writer (ASCII text, one page) so dry-run emails always
   carry a valid attachment when no browser is available.
"""
from __future__ import annotations

import html
import shutil
import subprocess
import tempfile
import textwrap
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, List, Optional

from app.config import settings

CHROMIUM_CANDIDATES = ("chromium", "chromium-browser", "google-chrome", "google-chrome-stable", "chrome")


def _f(value: Any) -> Optional[float]:
    try:
        v = float(value)
    except (TypeError, ValueError):
        return None
    return None if v != v else v


def _money(value: Any) -> str:
    v = _f(value)
    return "–" if v is None else f"{v:,.0f}"


def _num(value: Any, digits: int = 2) -> str:
    v = _f(value)
    return "–" if v is None else f"{v:,.{digits}f}"


def _pct(value: Any, digits: int = 1) -> str:
    v = _f(value)
    return "–" if v is None else f"{v:.{digits}f}%"


def _signed(value: Any, digits: int = 1) -> str:
    v = _f(value)
    if v is None:
        return "–"
    return f"{'+' if v > 0 else ''}{v:.{digits}f}%"


def _compact(value: Any, currency: str = "") -> str:
    v = _f(value)
    if v is None:
        return "–"
    symbol = {"USD": "$", "HKD": "HK$", "CNY": "RMB ", "EUR": "€", "GBP": "£", "JPY": "¥"}.get(
        (currency or "").upper(), f"{currency} " if currency else ""
    )
    sign = "-" if v < 0 else ""
    v = abs(v)
    if v >= 1e12:
        return f"{sign}{symbol}{v / 1e12:.2f}T"
    if v >= 1e9:
        return f"{sign}{symbol}{v / 1e9:.1f}B"
    if v >= 1e6:
        return f"{sign}{symbol}{v / 1e6:.1f}M"
    return f"{sign}{symbol}{v:,.0f}"


def _e(value: Any) -> str:
    return html.escape("" if value is None else str(value))


def _clamp(value: Any, limit: int = 700) -> str:
    text = "" if value is None else str(value)
    if len(text) <= limit:
        return text
    return text[:limit].rsplit(" ", 1)[0].rstrip(" ,.;") + "…"


INDUSTRIAL_ROWS = [
    ("Revenue", "income", "revenue", "money"),
    ("Operating income", "income", "operating_income", "money"),
    ("Net income", "income", "net_income", "money"),
    ("Pretax income", "income", "pretax_income", "money"),
    ("Tax rate", "income", "tax_rate", "pct"),
    ("Operating margin", "income", "operating_margin", "pct"),
    ("Net margin", "income", "net_margin", "pct"),
    ("Long-term debt", "balance", "total_debt", "money"),
    ("Shareholders' equity", "balance", "equity", "money"),
    ("Return on equity", "ratios", "roe", "pct"),
    ("Return on capital", "ratios", "roic", "pct"),
    ("Payout ratio", "ratios", "payout", "pct"),
    ("Operating cash flow", "cashflow", "cfo", "money"),
    ("Capital expenditure", "cashflow", "capex", "money"),
    ("Free cash flow", "cashflow", "fcf", "money"),
]

FINANCIAL_ROWS = [
    ("Net interest income", "financial", "net_interest_income", "money"),
    ("Noninterest revenue", "financial", "noninterest_revenue", "money"),
    ("Noninterest expense", "financial", "noninterest_expense", "money"),
    ("Net income", "income", "net_income", "money"),
    ("Loans", "financial", "loans", "money"),
    ("Loan loss provision", "financial", "loan_loss_provision", "money"),
    ("Total assets", "balance", "total_assets", "money"),
    ("Shareholders' equity", "balance", "equity", "money"),
    ("Return on equity", "ratios", "roe", "pct"),
    ("Debt / equity", "ratios", "debt_equity", "pct"),
    ("Payout ratio", "ratios", "payout", "pct"),
]

PER_SHARE_ROWS = [
    ("Earnings per share", "eps", "eps"),
    ("Dividends per share", "dps", "dps"),
    ("Book value per share", "bvps", None),
    ("Sales per share", "sales_ps", None),
    ("Cash flow per share", "cfps", None),
]


def _cell(value: Any, kind: str, annual: bool = True) -> str:
    if not annual:
        return "n/a"
    v = _f(value)
    if v is None:
        return "–"
    if kind == "money":
        return _money(v)
    if kind == "pct":
        return _pct(v)
    if kind == "price":
        return _num(v, 2)
    return _num(v, 2)


def _read(history: Dict[str, Any], source: str, key: str, index: int) -> Any:
    series = (history.get(source) or {}).get(key)
    if isinstance(series, list) and index < len(series):
        return series[index]
    return None


def render_report_html(report: Dict[str, Any]) -> str:
    meta = report.get("meta") or {}
    quote = report.get("quote") or {}
    history = report.get("history") or {}
    growth = report.get("growth") or {}
    valuation = report.get("valuation") or {}
    target = valuation.get("target") or {}
    scenarios = valuation.get("scenarios") or {}
    assumptions = valuation.get("assumptions") or {}
    business = report.get("business") or {}
    years = history.get("fiscal_years") or []
    flags = history.get("annual_flags") or [True] * len(years)
    projections = valuation.get("projection_years") or []
    currency = meta.get("reporting_currency") or "USD"
    trading = meta.get("trading_currency") or currency
    sector = meta.get("sector") or "industrial"
    income_rows = FINANCIAL_ROWS if sector == "bank" else INDUSTRIAL_ROWS
    span = len(years) + len(projections)

    def stat(label: str, value: str, hint: str = "") -> str:
        return f"<div class=stat><span>{_e(label)}</span><strong>{_e(value)}</strong><em>{_e(hint)}</em></div>"

    rating = target.get("rating")
    rating_color = {1: "#1d6b40", 2: "#3c7549", 3: "#8a6a1c", 4: "#a2592a", 5: "#962b2b"}.get(
        rating, "#6b6356"
    )

    valuation_html = "".join(
        [
            stat("P/E", _num(valuation.get("pe"), 1), f"EPS {_num(quote.get('eps_ttm'))}"),
            stat("P/B", _num(valuation.get("pb"), 2), f"BVPS {_num(quote.get('book_value_per_share'))}"),
            stat("P/S", _num(valuation.get("ps"), 2)),
            stat("Div yield", _pct(valuation.get("dividend_yield")), f"DPS {_num(quote.get('dps_ttm'))}"),
            stat("Earn. yield", _pct(valuation.get("earnings_yield"))),
            stat("Beta", _num(quote.get("beta"))),
        ]
    )

    scenario_rows = "".join(
        f"<tr class={'base' if key == 'base' else ''}><td>{key}</td>"
        f"<td>{_signed(scenarios.get(key, {}).get('growth_pct'))}</td>"
        f"<td>{_num(scenarios.get(key, {}).get('eps'))}</td>"
        f"<td>{_num(scenarios.get(key, {}).get('price'))}</td></tr>"
        for key in ("bear", "base", "bull")
    )

    growth_rows = "".join(
        f"<tr><td>{_e(label)}</td><td>{_signed((growth.get(key) or {}).get('y1'))}</td>"
        f"<td>{_signed((growth.get(key) or {}).get('y3'))}</td>"
        f"<td>{_signed((growth.get(key) or {}).get('y5'))}</td>"
        f"<td>{_signed((growth.get(key) or {}).get('y10'))}</td></tr>"
        for key, label in (
            ("eps", "EPS"),
            ("revenue", "Revenue"),
            ("dps", "DPS"),
            ("book", "BVPS"),
            ("net_income", "Net income"),
        )
    )

    year_heads = "".join(
        f"<th class={'interim' if flags[i] is False else ''}>{year}{'†' if flags[i] is False else ''}</th>"
        for i, year in enumerate(years)
    )
    proj_heads = "".join(f"<th class=proj>{row.get('year')}E</th>" for row in projections)

    table_rows = [f"<tr class=block><td>Per share</td><td colspan={span}>({_e(currency)} per share)</td></tr>"]
    for label, key, proj_key in PER_SHARE_ROWS:
        cells = "".join(
            f"<td>{_cell((history.get('per_share') or {}).get(key, [None] * len(years))[i], 'num', flags[i])}</td>"
            for i in range(len(years))
        )
        proj_cells = "".join(
            f"<td class=proj>{_cell(row.get(proj_key), 'num') if proj_key else '–'}</td>" for row in projections
        )
        table_rows.append(f"<tr><td class=label>{_e(label)}</td>{cells}{proj_cells}</tr>")

    table_rows.append(
        f"<tr class=block><td>{'Financial statement' if sector == 'bank' else 'Income &amp; cash flow'}</td>"
        f"<td colspan={span}>({_e(currency)} millions unless noted)</td></tr>"
    )
    for label, source, key, kind in income_rows:
        cells = "".join(
            f"<td>{_cell(_read(history, source, key, i), kind, flags[i])}</td>" for i in range(len(years))
        )
        proj_cells = "".join("<td class=proj></td>" for _ in projections)
        table_rows.append(f"<tr><td class=label>{_e(label)}</td>{cells}{proj_cells}</tr>")

    table_rows.append(
        f"<tr class=block><td>Valuation</td><td colspan={span}>({_e(trading)} per share)</td></tr>"
    )
    for label, key in (("Price (model)", "price"), ("P/E (model)", "pe")):
        hist_cells = "".join("<td class=muted>–</td>" for _ in years)
        proj_cells = "".join(f"<td class=proj>{_num(row.get(key))}</td>" for row in projections)
        table_rows.append(f"<tr><td class=label>{_e(label)}</td>{hist_cells}{proj_cells}</tr>")

    missing = report.get("missing") or {}
    missing_keys = [k for k in (report.get("missing_fields") or []) if k != "note"][:4]
    missing_html = ""
    if missing_keys:
        items = "".join(
            f"<li><b>{_e(k.replace('_', ' '))}</b>: {_e(missing.get(k) or 'Unavailable.')}</li>" for k in missing_keys
        )
        missing_html = f"<section><h2>Data notes ({len(missing_keys)})</h2><ul class=notes>{items}</ul></section>"

    footnotes = "".join(f"<li>{_e(note)}</li>" for note in (report.get("footnotes") or [])[:5])
    subtitle = f"{_e(meta.get('exchange') or '—')} · {_e(meta.get('ticker'))} · {_e(meta.get('sector_label') or ('Financials' if sector == 'bank' else 'Industrials'))}"
    if currency == trading:
        fx_note = "Price and statements aligned"
    else:
        fx_note = f"FX 1 {currency} = {meta.get('fx_to_trading')} {trading}"
    summary = _e(_clamp(business.get("summary") or "No business summary available.", 700))
    employees = business.get("employees")
    emp_text = f"{employees:,}" if isinstance(employees, int) else "–"

    return f"""<!doctype html>
<html lang="en"><head><meta charset="utf-8"><title>{_e(meta.get('ticker'))} one-page report</title>
<style>
@page {{ size: Letter landscape; margin: 0.3in; }}
* {{ box-sizing: border-box; }}
html, body {{ margin: 0; padding: 0; color: #1b1917; font-family: Georgia, "Times New Roman", serif; }}
body {{ font-size: 8.2pt; }}
.page {{ border-top: 3px solid #14324d; padding-top: 6px; }}
header {{ display: grid; grid-template-columns: 2.3fr 1fr 1fr 1fr 1fr; gap: 12px; align-items: end;
  border-bottom: 1.5px solid #1b1917; padding-bottom: 6px; }}
.kicker {{ font: 6pt/1.2 Arial, sans-serif; letter-spacing: .14em; text-transform: uppercase; color: #6b6356; }}
h1 {{ margin: 2px 0 0; font-size: 20pt; line-height: 1.02; }}
.sub {{ font: 7.2pt/1.3 Arial, sans-serif; color: #6b6356; margin-top: 2px; }}
.metric {{ border-left: 1px solid #d5cfc2; padding-left: 8px; }}
.metric label {{ display: block; font: 5.8pt/1.2 Arial, sans-serif; letter-spacing: .1em; text-transform: uppercase; color: #7a7264; }}
.metric strong {{ display: block; font-size: 11.5pt; line-height: 1.15; }}
.metric small {{ display: block; font: 5.8pt/1.25 Arial, sans-serif; color: #8a8274; }}
.body {{ display: grid; grid-template-columns: 1.45in 1fr 1.75in; gap: .10in; padding-top: 6px; }}
aside {{ display: flex; flex-direction: column; gap: 5px; }}
section {{ border-top: 1px solid #1b1917; padding-top: 3px; }}
h2 {{ margin: 0 0 3px; font: 700 6.4pt/1.2 Arial, sans-serif; letter-spacing: .12em; text-transform: uppercase; color: #14324d; }}
.stats {{ display: grid; grid-template-columns: 1fr 1fr; gap: 2px 6px; }}
.stat {{ border-bottom: 1px dotted #d8d2c5; padding-bottom: 1px; }}
.stat span {{ display: block; font: 5.4pt/1.2 Arial, sans-serif; text-transform: uppercase; color: #7a7264; }}
.stat strong {{ display: block; font-size: 9.5pt; line-height: 1.1; }}
.stat em {{ display: block; font: normal 5.2pt/1.2 Arial, sans-serif; color: #8a8274; }}
.rating {{ color: {rating_color}; }}
.rating .circle {{ float: left; width: 25px; height: 25px; margin-right: 6px; border: 1.5px solid currentColor; border-radius: 50%;
  text-align: center; line-height: 25px; font-size: 13pt; font-weight: bold; }}
.rating .label {{ font-size: 10pt; font-weight: bold; }}
.rating p {{ margin: 3px 0 0; font-size: 5.8pt; line-height: 1.25; color: #4d463c; }}
.scale {{ font: 5.2pt/1.2 Arial, sans-serif; color: #8a8274; }}
.targets {{ display: grid; grid-template-columns: 1fr 1.1fr 1fr; gap: 3px; }}
.targets div {{ border: 1px solid #d5cfc2; padding: 2px; text-align: center; }}
.targets .mid {{ border: 1.5px solid #14324d; background: #f3f5f7; }}
.targets span {{ display: block; font: 5.2pt/1.2 Arial, sans-serif; text-transform: uppercase; color: #7a7264; }}
.targets strong {{ font-size: 9pt; }}
.targets .mid strong {{ font-size: 10.5pt; }}
.small {{ margin: 2px 0 0; font: 5.4pt/1.25 Arial, sans-serif; color: #8a8274; }}
table {{ width: 100%; border-collapse: collapse; font-variant-numeric: tabular-nums; }}
.mini th, .mini td {{ padding: 1px 2px; border-bottom: 1px solid #e2ddd1; text-align: right; font-size: 6.4pt; }}
.mini th {{ font: 600 5.4pt/1.2 Arial, sans-serif; text-transform: uppercase; color: #7a7264; }}
.mini th:first-child, .mini td:first-child {{ text-align: left; }}
.mini tr.base td {{ background: #f3f5f7; font-weight: bold; }}
.mini td:first-child {{ text-transform: capitalize; }}
.business p {{ margin: 0 0 3px; font-size: 6.6pt; line-height: 1.26; color: #3a352d; }}
.business .kv {{ display: flex; justify-content: space-between; border-bottom: 1px dotted #d8d2c5; font-size: 6.2pt; padding: 1px 0; }}
.notes {{ margin: 0; padding-left: 11px; }}
.notes li, ol.foot li {{ font: 5.6pt/1.22 Arial, sans-serif; color: #5f574b; margin-bottom: .5px; }}
ol.foot {{ margin: 0; padding-left: 11px; }}
.disc {{ margin: 3px 0 0; border-top: 1px solid #d5cfc2; padding-top: 2px; font: 5.2pt/1.22 Arial, sans-serif; color: #8a8274; }}
main h2 {{ font-size: 9.5pt; letter-spacing: .02em; text-transform: none; color: #1b1917; margin: 0 0 2px; }}
.main-head {{ display: flex; justify-content: space-between; align-items: baseline; border-bottom: 1.5px solid #1b1917; padding-bottom: 2px; }}
.main-head span {{ font: 5.2pt/1.2 Arial, sans-serif; color: #8a8274; }}
.grid {{ table-layout: fixed; font-size: 7.4pt; }}
.grid th, .grid td {{ padding: 1px 1.5px; border-bottom: .5px solid #e4dfd3; text-align: right; white-space: nowrap; overflow: hidden; }}
.grid thead th {{ font: 600 5.6pt/1.2 Arial, sans-serif; color: #4d463c; background: #f5f1e8; border-bottom: 1px solid #b9b2a4; }}
.grid th.label {{ width: 25%; text-align: left; }}
.grid th.group {{ text-align: center; border-left: 1px solid #d5cfc2; }}
.grid th.proj {{ background: #f7efdc; border-left: 1px solid #e0d3b4; }}
.grid td.label {{ text-align: left; font-size: 6.5pt; }}
.grid tr.block td {{ background: #e9edf1; font: 700 5.4pt/1.2 Arial, sans-serif; text-transform: uppercase;
  letter-spacing: .07em; color: #14324d; text-align: left; border-bottom: 1px solid #b9b2a4; }}
.grid tr.block td:last-child {{ text-transform: none; text-align: right; font-weight: normal; color: #7a7264; }}
.grid td.proj {{ background: #fbf6ea; border-left: 1px solid #eee2c6; }}
.grid td.muted {{ color: #b3ac9e; }}
.grid th.interim {{ color: #a2592a; }}
.foot-note {{ margin: 2px 0 0; font: 5.2pt/1.25 Arial, sans-serif; color: #8a8274; }}
footer {{ display: flex; justify-content: space-between; margin-top: 5px; padding-top: 2px; border-top: 1px solid #b9b2a4;
  font: 5.2pt/1.2 Arial, sans-serif; color: #8a8274; }}
</style></head>
<body><div class="page">
<header>
  <div>
    <div class="kicker">Equity Research · One-Page Report{' · Partial data' if meta.get('partial') else ''}</div>
    <h1>{_e(meta.get('name'))}</h1>
    <div class="sub">{subtitle}</div>
  </div>
  <div class="metric"><label>Price ({_e(trading)})</label><strong>{_num(quote.get('price'))}</strong><small>as of {_e((quote.get('as_of') or '')[:10])}</small></div>
  <div class="metric"><label>Market cap</label><strong>{_compact(quote.get('market_cap'), trading)}</strong><small>{_e(trading)}</small></div>
  <div class="metric"><label>52-week range</label><strong>{_num(quote.get('week52_low'))} – {_num(quote.get('week52_high'))}</strong><small>{_e(trading)}</small></div>
  <div class="metric"><label>Statement currency</label><strong>{_e(currency)}</strong><small>{fx_note}</small></div>
</header>
<div class="body">
  <aside>
    <section><h2>Valuation snapshot</h2><div class="stats">{valuation_html}</div></section>
    <section class="rating"><h2>Our rating</h2>
      <div class="circle">{rating if rating else '—'}</div>
      <div class="label">{_e(target.get('rating_label') or 'Not rated')}</div>
      <div class="small">3-yr annualized TSR {_signed(target.get('annualized_return_pct'))} · confidence {_e(target.get('confidence') or '—')}</div>
      <p>{_e(target.get('rating_reason') or 'Model blend of historical EPS growth, a Gordon-growth P/E band and dividends.')}</p>
      <div class="scale">1 Top Pick · 2 Attractive · 3 Neutral · 4 Cautious · 5 Avoid</div>
    </section>
    <section><h2>3-year target range</h2>
      <div class="targets"><div><span>Low</span><strong>{_num(target.get('low'))}</strong></div>
        <div class="mid"><span>Base</span><strong>{_num(target.get('mid'))}</strong></div>
        <div><span>High</span><strong>{_num(target.get('high'))}</strong></div></div>
      <p class="small">{_e(trading)} · P/E band {_num((valuation.get('pe_band_model') or [None])[0], 1)}–{_num((valuation.get('pe_band_model') or [None, None])[1], 1)}</p>
    </section>
    <section><h2>Scenario assumptions</h2>
      <table class="mini"><thead><tr><th>Scenario</th><th>EPS g</th><th>3y EPS</th><th>Price</th></tr></thead><tbody>{scenario_rows}</tbody></table>
      <p class="small">Payout {_pct(assumptions.get('payout_used_pct'), 0)}{' (assumed)' if assumptions.get('payout_assumed') else ''} · terminal g {_pct(assumptions.get('terminal_growth_pct'), 0)}</p>
    </section>
  </aside>
  <main>
    <div class="main-head"><h2>Ten-year record &amp; projection</h2><span>Statement currency: {_e(currency)} millions</span></div>
    <table class="grid"><thead>
      <tr><th class="label" rowspan="2">Line item</th><th class="group" colspan={len(years)}>Fiscal year</th><th class="group proj" colspan={len(projections)}>Projection (base)</th></tr>
      <tr>{year_heads}{proj_heads}</tr>
    </thead><tbody>{''.join(table_rows)}</tbody></table>
    <p class="foot-note">† Interim-only period shown as n/a. Projections use base-case EPS growth and a model P/E; they are not company guidance.</p>
  </main>
  <aside>
    <section><h2>Growth rates</h2><table class="mini"><thead><tr><th>Metric</th><th>1Y</th><th>3Y</th><th>5Y</th><th>10Y</th></tr></thead><tbody>{growth_rows}</tbody></table></section>
    <section class="business"><h2>Business</h2><p>{summary}</p>
      <div class="kv"><span>Industry</span><b>{_e(business.get('industry') or '–')}</b></div>
      <div class="kv"><span>Employees</span><b>{emp_text}</b></div>
      <div class="kv"><span>Website</span><b>{_e(business.get('website') or '–')}</b></div>
    </section>
    {missing_html}
    <section><h2>Footnotes</h2><ol class="foot">{footnotes}</ol>
      <p class="disc">Prepared from public filings and Yahoo Finance quotes. Figures are in {_e(currency)} unless stated; prices in {_e(trading)}. Model outputs are estimates, not investment advice. Rating scale and layout are COMLB's own; no Value Line marks or rankings are used.</p>
    </section>
  </aside>
</div>
<footer><span>{_e(meta.get('ticker'))} · {_e(meta.get('name'))}</span><span>Generated {datetime.now().strftime('%b %d, %Y %H:%M')} · COMLB</span></footer>
</div></body></html>"""


def _find_chromium() -> Optional[str]:
    if settings.chromium_bin:
        return settings.chromium_bin if Path(settings.chromium_bin).exists() else None
    for name in CHROMIUM_CANDIDATES:
        found = shutil.which(name)
        if found:
            return found
    return None


def _html_to_pdf_with_playwright(html_text: str) -> Optional[bytes]:
    try:
        from playwright.sync_api import sync_playwright
    except Exception:
        return None
    try:
        with sync_playwright() as p:
            browser = p.chromium.launch(args=["--no-sandbox", "--disable-dev-shm-usage"])
            page = browser.new_page()
            page.set_content(html_text, wait_until="load")
            pdf = page.pdf(format="Letter", landscape=True, print_background=True, prefer_css_page_size=True)
            browser.close()
            return pdf if pdf.startswith(b"%PDF") else None
    except Exception:
        return None


def _html_to_pdf_with_chromium(html_text: str) -> Optional[bytes]:
    binary = _find_chromium()
    if not binary:
        return None
    with tempfile.TemporaryDirectory(prefix="comlb-report-") as tmp:
        html_path = Path(tmp) / "report.html"
        pdf_path = Path(tmp) / "report.pdf"
        html_path.write_text(html_text, encoding="utf-8")
        try:
            subprocess.run(
                [
                    binary,
                    "--headless",
                    "--no-sandbox",
                    "--disable-gpu",
                    "--disable-dev-shm-usage",
                    "--no-pdf-header-footer",
                    f"--print-to-pdf={pdf_path}",
                    html_path.as_uri(),
                ],
                check=False,
                capture_output=True,
                timeout=90,
            )
        except Exception:
            return None
        if pdf_path.exists():
            data = pdf_path.read_bytes()
            if data.startswith(b"%PDF") and len(data) > 1000:
                return data
    return None


def _fallback_pdf(report: Dict[str, Any]) -> bytes:
    """Minimal one-page ASCII PDF used only when no browser is available."""
    meta = report.get("meta") or {}
    quote = report.get("quote") or {}
    valuation = report.get("valuation") or {}
    target = valuation.get("target") or {}
    lines: List[str] = [
        f"{meta.get('name') or ''} ({meta.get('ticker') or ''})",
        f"Price: {_num(quote.get('price'))} {meta.get('trading_currency') or ''}   "
        f"Market cap: {_compact(quote.get('market_cap'), meta.get('trading_currency') or '')}",
        f"P/E {_num(valuation.get('pe'), 1)}   P/B {_num(valuation.get('pb'), 2)}   "
        f"Yield {_pct(valuation.get('dividend_yield'))}   Rating {target.get('rating') or 'NR'} "
        f"({target.get('rating_label') or 'Not rated'})",
        f"3-yr target: low {_num(target.get('low'))} / base {_num(target.get('mid'))} / high {_num(target.get('high'))}",
        "",
        f"Fiscal years: {', '.join(str(y) for y in (report.get('history') or {}).get('fiscal_years') or [])}",
        "",
        "Generated by COMLB. Headless Chromium was unavailable; this is a text fallback.",
    ]
    for footnote in (report.get("footnotes") or [])[:4]:
        lines.extend(textwrap.wrap(str(footnote), width=110)[:3])
    content_lines = ["BT", "/F1 10 Tf", "40 570 Td", "14 TL"]
    for line in lines[:40]:
        safe = line.encode("ascii", "replace").decode("ascii").replace("\\", "\\\\").replace("(", "\\(").replace(")", "\\)")
        content_lines.append(f"({safe}) Tj T*")
    content_lines.append("ET")
    stream = "\n".join(content_lines).encode("ascii")

    objects = [
        b"<< /Type /Catalog /Pages 2 0 R >>",
        b"<< /Type /Pages /Kids [3 0 R] /Count 1 >>",
        b"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 792 612] /Resources << /Font << /F1 4 0 R >> >> /Contents 5 0 R >>",
        b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>",
        b"<< /Length " + str(len(stream)).encode() + b" >>\nstream\n" + stream + b"\nendstream",
    ]
    out = bytearray(b"%PDF-1.4\n")
    offsets = [0]
    for index, obj in enumerate(objects, start=1):
        offsets.append(len(out))
        out += f"{index} 0 obj\n".encode() + obj + b"\nendobj\n"
    xref = len(out)
    out += f"xref\n0 {len(objects) + 1}\n".encode()
    out += b"0000000000 65535 f \n"
    for offset in offsets[1:]:
        out += f"{offset:010d} 00000 n \n".encode()
    out += (
        f"trailer\n<< /Size {len(objects) + 1} /Root 1 0 R >>\nstartxref\n{xref}\n%%EOF\n".encode()
    )
    return bytes(out)


def render_report_pdf(report: Dict[str, Any]) -> Dict[str, Any]:
    """Return {ok, bytes, engine, error} for a one-page report."""
    html_text = render_report_html(report)
    data = _html_to_pdf_with_playwright(html_text)
    engine = "playwright"
    if data is None:
        data = _html_to_pdf_with_chromium(html_text)
        engine = "chromium"
    if data is None:
        data = _fallback_pdf(report)
        engine = "fallback"
    return {"ok": True, "bytes": data, "engine": engine, "error": None}
