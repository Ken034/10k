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
    business = report.get("business") or {}
    story = report.get("story") or {}
    years = history.get("fiscal_years") or []
    flags = history.get("annual_flags") or [True] * len(years)
    currency = meta.get("reporting_currency") or "USD"
    trading = meta.get("trading_currency") or currency
    sector = meta.get("sector") or "industrial"
    income_rows = FINANCIAL_ROWS if sector == "bank" else INDUSTRIAL_ROWS
    span = len(years)

    def stat(label: str, value: str, hint: str = "") -> str:
        return f"<div class=stat><span>{_e(label)}</span><strong>{_e(value)}</strong><em>{_e(hint)}</em></div>"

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

    table_rows = [f"<tr class=block><td>Per share</td><td colspan={span}>({_e(currency)} per share)</td></tr>"]
    for label, key, _proj_key in PER_SHARE_ROWS:
        cells = "".join(
            f"<td>{_cell((history.get('per_share') or {}).get(key, [None] * len(years))[i], 'num', flags[i])}</td>"
            for i in range(len(years))
        )
        table_rows.append(f"<tr><td class=label>{_e(label)}</td>{cells}</tr>")

    table_rows.append(
        f"<tr class=block><td>{'Financial statement' if sector == 'bank' else 'Income &amp; cash flow'}</td>"
        f"<td colspan={span}>({_e(currency)} millions unless noted)</td></tr>"
    )
    for label, source, key, kind in income_rows:
        cells = "".join(
            f"<td>{_cell(_read(history, source, key, i), kind, flags[i])}</td>" for i in range(len(years))
        )
        table_rows.append(f"<tr><td class=label>{_e(label)}</td>{cells}</tr>")

    milestones = list(story.get("milestones") or [])[:7]
    if not milestones and years:
        revenue = (history.get("income") or {}).get("revenue") or []
        dps = (history.get("per_share") or {}).get("dps") or []
        eps = (history.get("per_share") or {}).get("eps") or []
        if revenue and revenue[0] is not None:
            milestones.append({"year": years[0], "text": f"Opens our ten-year record with revenue of {_money(revenue[0])} million."})
        for i, year in enumerate(years):
            if i < len(dps) and dps[i] is not None and dps[i] > 0:
                milestones.append({"year": year, "text": f"First dividend in the record: {_num(dps[i])} per share."})
                break
        peak = None
        for i, value in enumerate(revenue):
            if value is not None and (peak is None or value > revenue[peak]):
                peak = i
        if peak is not None and years[peak] != years[-1]:
            milestones.append({"year": years[peak], "text": f"Record revenue of {_money(revenue[peak])} million before the latest year."})
        if revenue and revenue[-1] is not None:
            tail = f", EPS {_num(eps[-1])}" if eps and eps[-1] is not None else ""
            milestones.append({"year": years[-1], "text": f"Latest reported revenue {_money(revenue[-1])} million{tail}."})
    timeline_html = "".join(
        f"<li><span class=yr>{_e(item.get('year'))}</span><p>{_e(item.get('text'))}</p></li>" for item in milestones
    )
    story_paragraphs = "".join(
        f"<p>{_e(_clamp(text, 420))}</p>" for text in (story.get("paragraphs") or [])[:2]
    )
    if not story_paragraphs and story.get("intro"):
        story_paragraphs = f"<p>{_e(_clamp(story['intro'], 420))}</p>"
    if story.get("url"):
        source_note = (
            f'Text adapted from <a href="{_e(story["url"])}">{_e(story.get("source") or "Wikipedia")}</a>, '
            'licensed under <a href="https://creativecommons.org/licenses/by-sa/4.0/">CC BY-SA 4.0</a>; '
            "contributors listed in the article history. Edited by COMLB."
        )
    else:
        source_note = "Milestones summarised from COMLB research notes and the statement record."
    employees = business.get("employees")
    emp_text = f"{employees:,}" if isinstance(employees, int) else "–"
    footnotes = "".join(f"<li>{_e(note)}</li>" for note in (report.get("footnotes") or [])[:5])
    subtitle = f"{_e(meta.get('exchange') or '—')} · {_e(meta.get('ticker'))} · {_e(meta.get('sector_label') or ('Financials' if sector == 'bank' else 'Industrials'))}"
    if currency == trading:
        fx_note = "Price and statements aligned"
    else:
        fx_note = f"FX 1 {currency} = {meta.get('fx_to_trading')} {trading}"

    return f"""<!doctype html>
<html lang="en"><head><meta charset="utf-8"><title>{_e(meta.get('ticker'))} one-page report</title>
<style>
@page {{ size: Letter landscape; margin: 0.28in; }}
* {{ box-sizing: border-box; }}
html, body {{ margin: 0; padding: 0; color: #1b1917; font-family: "Courier New", Courier, monospace; }}
body {{ font-size: 8pt; }}
.page {{ border-top: 3px solid #14324d; padding-top: 5px; }}
header {{ display: grid; grid-template-columns: 2.3fr 1fr 1fr 1fr 1fr; gap: 12px; align-items: end;
  border-bottom: 1.5px solid #1b1917; padding-bottom: 4px; }}
.kicker {{ font: 5.6pt/1.2 "Courier New", Courier, monospace; letter-spacing: .14em; text-transform: uppercase; color: #6b6356; }}
h1 {{ margin: 2px 0 0; font-size: 17pt; line-height: 1.02; }}
.sub {{ font: 6.8pt/1.3 "Courier New", Courier, monospace; color: #6b6356; margin-top: 2px; }}
.metric {{ border-left: 1px solid #d5cfc2; padding-left: 8px; }}
.metric label {{ display: block; font: 5.4pt/1.2 "Courier New", Courier, monospace; letter-spacing: .1em; text-transform: uppercase; color: #7a7264; }}
.metric strong {{ display: block; font-size: 10.5pt; line-height: 1.15; }}
.metric small {{ display: block; font: 5.4pt/1.25 "Courier New", Courier, monospace; color: #8a8274; }}
.body {{ display: grid; grid-template-columns: 1.45in 1fr 1.75in; gap: .10in; padding-top: 4px; }}
aside {{ display: flex; flex-direction: column; gap: 3px; }}
section {{ border-top: 1px solid #1b1917; padding-top: 3px; }}
h2 {{ margin: 0 0 2px; font: 700 6pt/1.2 "Courier New", Courier, monospace; letter-spacing: .12em; text-transform: uppercase; color: #14324d; }}
.stats {{ display: grid; grid-template-columns: 1fr 1fr; gap: 2px 6px; }}
.stat {{ border-bottom: 1px dotted #d8d2c5; padding-bottom: 1px; }}
.stat span {{ display: block; font: 5pt/1.2 "Courier New", Courier, monospace; text-transform: uppercase; color: #7a7264; }}
.stat strong {{ display: block; font-size: 8.8pt; line-height: 1.1; }}
.stat em {{ display: block; font: normal 4.9pt/1.2 "Courier New", Courier, monospace; color: #8a8274; }}
.small {{ margin: 2px 0 0; font: 5pt/1.25 "Courier New", Courier, monospace; color: #8a8274; }}
table {{ width: 100%; border-collapse: collapse; font-variant-numeric: tabular-nums; }}
.mini th, .mini td {{ padding: 1px 2px; border-bottom: 1px solid #e2ddd1; text-align: right; font-size: 6pt; }}
.mini th {{ font: 600 5pt/1.2 "Courier New", Courier, monospace; text-transform: uppercase; color: #7a7264; }}
.mini th:first-child, .mini td:first-child {{ text-align: left; }}
.growth {{ table-layout: fixed; width: 100%; font-size: 4.8pt; }}
.growth th, .growth td {{ padding: 0.5px 1px; text-align: right; white-space: nowrap; }}
.growth th {{ font: 600 4.6pt/1.2 "Courier New", Courier, monospace; text-transform: uppercase; color: #7a7264; }}
.growth th:first-child, .growth td:first-child {{ text-align: left; white-space: normal; width: 26%; }}
.story p {{ margin: 0 0 2px; font-size: 5.4pt; line-height: 1.15; color: #3a352d; }}
.story .kv {{ display: flex; justify-content: space-between; border-bottom: 1px dotted #d8d2c5; font-size: 5.4pt; padding: 1px 0; }}
.timeline {{ list-style: none; margin: 0 0 2px; padding: 0; }}
.timeline li {{ display: grid; grid-template-columns: 20px minmax(0, 1fr); gap: 2px; padding-bottom: 0; }}
.timeline .yr {{ font: 700 4.8pt/1.3 "Courier New", Courier, monospace; color: #14324d; background: #e8edf1; border: .5px solid #b9c6d2;
  text-align: center; align-self: start; }}
.timeline p {{ margin: 0; font-size: 5pt; line-height: 1.1; color: #3a352d; }}
.story a {{ color: #14324d; }}
ol.foot li {{ font: 5pt/1.18 "Courier New", Courier, monospace; color: #5f574b; margin-bottom: 0; }}
ol.foot {{ margin: 0; padding-left: 11px; }}
.disc {{ margin: 2px 0 0; border-top: 1px solid #d5cfc2; padding-top: 2px; font: 4.9pt/1.18 "Courier New", Courier, monospace; color: #8a8274; }}
main h2 {{ font-size: 8.8pt; letter-spacing: .02em; text-transform: none; color: #1b1917; margin: 0 0 2px; }}
.main-head {{ display: flex; justify-content: space-between; align-items: baseline; border-bottom: 1.5px solid #1b1917; padding-bottom: 2px; }}
.main-head span {{ font: 4.9pt/1.2 "Courier New", Courier, monospace; color: #8a8274; }}
.grid {{ table-layout: fixed; font-size: 6.2pt; }}
.grid th, .grid td {{ padding: 0.4px 1.5px; line-height: 1.05; border-bottom: .5px solid #e4dfd3; text-align: right; white-space: nowrap; overflow: hidden; }}
.grid thead th {{ font: 600 5pt/1.2 "Courier New", Courier, monospace; color: #4d463c; background: #f5f1e8; border-bottom: 1px solid #b9b2a4; }}
.grid th.label {{ width: 25%; text-align: left; }}
.grid th.group {{ text-align: center; border-left: 1px solid #d5cfc2; }}
.grid td.label {{ text-align: left; font-size: 5.8pt; }}
.grid tr.block td {{ background: #e9edf1; font: 700 4.8pt/1.2 "Courier New", Courier, monospace; text-transform: uppercase;
  letter-spacing: .07em; color: #14324d; text-align: left; border-bottom: 1px solid #b9b2a4; }}
.grid tr.block td:last-child {{ text-transform: none; text-align: right; font-weight: normal; color: #7a7264; }}
.grid th.interim {{ color: #a2592a; }}
.foot-note {{ margin: 2px 0 0; font: 4.9pt/1.2 "Courier New", Courier, monospace; color: #8a8274; }}
footer {{ display: flex; justify-content: space-between; margin-top: 3px; padding-top: 2px; border-top: 1px solid #b9b2a4;
  font: 4.9pt/1.2 "Courier New", Courier, monospace; color: #8a8274; }}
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
    <section><h2>Growth rates</h2><table class="growth"><thead><tr><th>Metric</th><th>1Y</th><th>3Y</th><th>5Y</th><th>10Y</th></tr></thead><tbody>{growth_rows}</tbody></table>
      <p class="small">Geometric CAGR; requires positive endpoints.</p></section>
  </aside>
  <main>
    <div class="main-head"><h2>Ten-year record</h2><span>Statement currency: {_e(currency)} millions (per-share in {_e(currency)})</span></div>
    <table class="grid"><thead>
      <tr><th class="label" rowspan="2">Line item</th><th class="group" colspan={len(years)}>Fiscal year</th></tr>
      <tr>{year_heads}</tr>
    </thead><tbody>{''.join(table_rows)}</tbody></table>
    <p class="foot-note">† Interim-only period: shown as n/a and not interpolated. Figures are as reported in the statement source; no forecasts or model estimates are included.</p>
  </main>
  <aside>
    <section class="story"><h2>History &amp; development</h2>
      {'<ul class="timeline">' + timeline_html + '</ul>' if timeline_html else '<p>No published history available for this issuer yet.</p>'}
      {story_paragraphs}
      <div class="kv"><span>Industry</span><b>{_e(business.get('industry') or '–')}</b></div>
      <div class="kv"><span>Employees</span><b>{emp_text}</b></div>
      <div class="kv"><span>Website</span><b>{_e(business.get('website') or '–')}</b></div>
      <p class="small">{source_note}</p>
    </section>
    <section><h2>Footnotes</h2><ol class="foot">{footnotes}</ol>
      <p class="disc">Prepared from public filings and Yahoo Finance quotes. Figures are in {_e(currency)} unless stated; prices in {_e(trading)}. History narrative is summarised from public sources and is not investment advice. Layout is COMLB's own and is not affiliated with Value Line; no Value Line logo, trade dress or ranking names are used.</p>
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
    story = report.get("story") or {}
    history = report.get("history") or {}
    years = history.get("fiscal_years") or []
    currency = meta.get("reporting_currency") or "USD"
    lines: List[str] = [
        f"{meta.get('name') or ''} ({meta.get('ticker') or ''})",
        f"Price: {_num(quote.get('price'))} {meta.get('trading_currency') or ''}   "
        f"Market cap: {_compact(quote.get('market_cap'), meta.get('trading_currency') or '')}",
        f"P/E {_num(valuation.get('pe'), 1)}   P/B {_num(valuation.get('pb'), 2)}   "
        f"Yield {_pct(valuation.get('dividend_yield'))}",
        "",
        f"Fiscal years: {', '.join(str(y) for y in years)}",
    ]
    if years:
        for label, source, key in (
            ("Revenue", "income", "revenue"),
            ("EPS", "per_share", "eps"),
            ("DPS", "per_share", "dps"),
        ):
            series = (history.get(source) or {}).get(key) or []
            if series and series[0] is not None and series[-1] is not None:
                lines.append(
                    f"{label} {years[0]}: {_num(series[0])} -> {years[-1]}: {_num(series[-1])}"
                    + (f" ({currency} millions)" if label == "Revenue" else f" ({currency} per share)")
                )
    lines.extend(["", "History & development:"])
    for item in (story.get("milestones") or [])[:6]:
        lines.extend(textwrap.wrap(f"{item.get('year')}: {item.get('text')}", width=110)[:2])
    lines.extend(
        [
            "",
            "Generated by COMLB. Headless Chromium was unavailable; this is a text fallback.",
        ]
    )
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
        b"<< /Type /Font /Subtype /Type1 /BaseFont /Courier >>",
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
