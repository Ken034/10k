from typing import Dict, List, Optional, Any
import math


MILLION = 1_000_000.0


def to_millions(val: Optional[float]) -> Optional[float]:
    if val is None:
        return None
    return round(val / MILLION, 2)


def safe_div(numerator: Optional[float], denominator: Optional[float]) -> Optional[float]:
    if numerator is None or denominator is None or denominator == 0:
        return None
    return numerator / denominator


def compute_cagr(start_val: Optional[float], end_val: Optional[float], years: int) -> Optional[float]:
    if start_val is None or end_val is None or start_val <= 0 or end_val <= 0 or years <= 0:
        return None
    return round((math.pow(end_val / start_val, 1.0 / years) - 1.0) * 100, 2)


def _normalize_share_basis(raw: Dict[str, Dict[int, Optional[float]]],
                           fiscal_years: List[int]) -> Dict[str, Dict[int, Optional[float]]]:
    """Shares, EPS and DPS on one consistent basis (latest split, per-ADS where the filer quotes ADS).

    SEC restates comparatives for splits in newer filings while dropped-out years
    keep as-reported values, so implied shares (net income / diluted EPS) jump by
    the split factor at the restatement boundary. Detect those jumps and roll
    every year forward. Filers quoting per-ADS EPS against ordinary-share counts
    (e.g. BABA, 1 ADS = 8 shares) are detected from the same identity.
    """
    ni = raw.get("net_income", {})
    eps_raw = raw.get("eps_diluted", {})
    direct = raw.get("shares_diluted", {})
    dps_raw = raw.get("dividends_per_share", {})
    paid = raw.get("dividends_paid", {})

    implied = {}
    for fy in fiscal_years:
        n, e = ni.get(fy), eps_raw.get(fy)
        implied[fy] = n / e if n is not None and e is not None and n > 0 and e > 0 else None

    ads = 1
    ratios = [direct[fy] / implied[fy] for fy in fiscal_years
              if direct.get(fy) and implied.get(fy) and direct[fy] / implied[fy] > 1.5]
    if len(ratios) >= 2:
        cand = round(sorted(ratios)[len(ratios) // 2])
        if cand >= 2 and sum(abs(r - cand) / cand < 0.05 for r in ratios) * 2 >= len(ratios):
            ads = cand

    ordinary, basis = {}, {}
    for fy in fiscal_years:
        im, d = implied.get(fy), direct.get(fy)
        if im:
            r = d / im if d else None
            if r and abs(r - ads) / ads < 0.05:
                ordinary[fy], basis[fy] = im * ads, ads
            elif r and 0.5 < r < 1.5:
                ordinary[fy], basis[fy] = im, 1
            elif d:
                ordinary[fy], basis[fy] = d, 1
            else:
                ordinary[fy], basis[fy] = im * ads, ads
        else:
            ordinary[fy], basis[fy] = d, 1
    ordinary = _normalize_share_scale(ordinary)

    events = []
    prev_fy, prev_val = None, None
    for fy in fiscal_years:
        v = ordinary.get(fy)
        if v and prev_val:
            r = v / prev_val
            if 1.8 < r < 60:
                k = round(r)
                if abs(r - k) / k < 0.12:
                    events.append((prev_fy, k))
        if v:
            prev_fy, prev_val = fy, v
    cumsplit = {fy: math.prod(k for ey, k in events if fy <= ey) for fy in fiscal_years}

    shares = {fy: ordinary[fy] * cumsplit[fy] / ads if ordinary.get(fy) else None
              for fy in fiscal_years}

    eps = {}
    for fy in fiscal_years:
        n, sh, e = ni.get(fy), shares.get(fy), eps_raw.get(fy)
        if n is not None and sh:
            eps[fy] = n / sh
        elif e is not None:
            e = e / cumsplit[fy]
            eps[fy] = e * ads if ads > 1 and basis.get(fy) == 1 else e
        else:
            eps[fy] = None

    dps = {}
    for fy in fiscal_years:
        d = dps_raw.get(fy)
        if d is None:
            dps[fy] = None
            continue
        sh = shares.get(fy)
        p = paid.get(fy)
        expected = abs(p) / sh if p is not None and sh else None
        val = d * cumsplit[fy] * (ads if basis.get(fy) == 1 else 1)
        if expected and expected > 0 and abs(val - expected) > 0.35 * expected:
            options = [d, val]
            if cumsplit[fy] > 1:
                options += [d / cumsplit[fy], d * ads / cumsplit[fy]]
            if ads > 1:
                options += [d * ads, d / ads]
            best = min(options, key=lambda c: abs(c - expected))
            if abs(best - expected) <= 0.35 * expected:
                val = best
        dps[fy] = val

    return {"shares": shares, "eps": eps, "dps": dps}


def _normalize_share_scale(shares: Dict[int, Optional[float]]) -> Dict[int, Optional[float]]:
    """
    Detect if shares are already reported in millions (e.g. MCD, UNH)
    vs raw share counts. Normalizes per-year because companies may switch
    reporting scale across years (e.g. MCD: raw shares before 2021, millions after).

    Heuristic per value:
    - < 100,000 → already in millions, multiply by 1M
    - >= 100,000 → raw shares, no adjustment
    """
    return {
        fy: v * MILLION if v is not None and 0 < v < 100_000 else v
        for fy, v in shares.items()
    }


def build_regular_metrics(raw: Dict[str, Dict[int, Optional[float]]], years: int = 15) -> Dict[str, Dict[int, Optional[float]]]:
    current_year = max(raw["revenue"].keys()) if raw["revenue"] else 0
    fiscal_years = list(range(current_year - years + 1, current_year + 1))

    metrics: Dict[str, Dict[int, Optional[float]]] = {}

    # Shares / EPS / DPS on one split- and ADS-consistent basis
    basis = _normalize_share_basis(raw, fiscal_years)
    shares = basis["shares"]

    metrics["shares_outstanding"] = {fy: round(v / MILLION) if v is not None else None for fy, v in shares.items()}
    metrics["revenue"] = {fy: to_millions(raw["revenue"].get(fy)) for fy in fiscal_years}
    metrics["depreciation"] = {fy: to_millions(raw["depreciation"].get(fy)) for fy in fiscal_years}
    metrics["net_profit"] = {fy: to_millions(raw["net_income"].get(fy)) for fy in fiscal_years}

    # EBITDA = Operating Income + Depreciation & Amortization
    # When operating income is unavailable (e.g. XOM uses custom XBRL taxonomy),
    # derive it from: Income Before Tax + Interest Expense
    ebitda = {}
    operating_margin = {}
    operating_income_series = {}
    for fy in fiscal_years:
        op_income = raw["operating_income"].get(fy)
        dna = raw["depreciation_and_amortization"].get(fy)
        # Fallback: derive operating income from income before tax + interest expense
        if op_income is None:
            ibt = raw["income_before_tax"].get(fy)
            interest = raw["interest_expense"].get(fy)
            if ibt is not None and interest is not None:
                op_income = ibt + interest
        operating_income_series[fy] = op_income
        if op_income is not None and dna is not None:
            e = op_income + dna
        elif op_income is not None:
            e = op_income
        else:
            e = None
        ebitda[fy] = e
        # Operating Margin = (EBITDA - Depreciation) / Revenue * 100
        rev = raw["revenue"].get(fy)
        dep = raw["depreciation"].get(fy)
        if e is not None and dep is not None and rev:
            operating_margin[fy] = round(((e - dep) / rev) * 100, 1)
        elif e is not None and rev:
            # No depreciation available — fall back to EBITDA / Revenue
            operating_margin[fy] = round(safe_div(e, rev) * 100, 1)
        else:
            operating_margin[fy] = None

    metrics["operating_margin"] = operating_margin
    metrics["operating_income"] = {
        fy: to_millions(operating_income_series.get(fy)) for fy in fiscal_years
    }

    # Per-share figures and the cash-flow / balance items the 1-page report needs.
    # These are stored alongside the legacy table; REGULAR_ROWS is unchanged.
    metrics["eps_diluted"] = {fy: round(v, 4) if v is not None else None for fy, v in basis["eps"].items()}

    metrics["stockholders_equity"] = {
        fy: to_millions(raw.get("stockholders_equity", {}).get(fy)) for fy in fiscal_years
    }
    metrics["total_assets"] = {
        fy: to_millions(raw.get("assets", {}).get(fy)) for fy in fiscal_years
    }
    metrics["capex"] = {
        fy: to_millions(abs(raw["capex"][fy]))
        if raw.get("capex", {}).get(fy) is not None else None
        for fy in fiscal_years
    }
    metrics["cfo"] = {
        fy: to_millions(raw.get("cfo", {}).get(fy)) for fy in fiscal_years
    }
    metrics["dividends_paid"] = {
        fy: to_millions(abs(raw["dividends_paid"][fy]))
        if raw.get("dividends_paid", {}).get(fy) is not None else None
        for fy in fiscal_years
    }
    metrics["dividends_per_share"] = {fy: basis["dps"].get(fy) for fy in fiscal_years}
    metrics["gross_profit"] = {
        fy: to_millions(raw.get("gross_profit", {}).get(fy)) for fy in fiscal_years
    }
    metrics["interest_expense"] = {
        fy: to_millions(raw.get("interest_expense", {}).get(fy)) for fy in fiscal_years
    }
    metrics["pretax_income"] = {
        fy: to_millions(
            raw.get("income_before_tax", {}).get(fy)
            if raw.get("income_before_tax", {}).get(fy) is not None
            else raw.get("pretax_income", {}).get(fy)
        )
        for fy in fiscal_years
    }

    income_tax_rate = {}
    for fy in fiscal_years:
        tax = raw["income_tax_expense"].get(fy)
        ebt = raw["income_before_tax"].get(fy)
        if tax is not None and ebt is not None and ebt != 0:
            income_tax_rate[fy] = round((tax / ebt) * 100, 1)
        else:
            income_tax_rate[fy] = None
    metrics["income_tax_rate"] = income_tax_rate

    net_profit_margin = {}
    for fy in fiscal_years:
        ni = raw["net_income"].get(fy)
        rev = raw["revenue"].get(fy)
        net_profit_margin[fy] = round(safe_div(ni, rev) * 100, 1) if ni is not None and rev else None
    metrics["net_profit_margin"] = net_profit_margin

    total_debt = {}
    for fy in fiscal_years:
        st = raw["short_term_debt"].get(fy) or 0
        lt = raw["long_term_debt"].get(fy) or 0
        total_debt[fy] = to_millions(st + lt) if (st or lt) else None
    metrics["long_term_debt"] = total_debt

    metrics["ppe"] = {fy: to_millions(raw["ppe"].get(fy)) for fy in fiscal_years}
    metrics["inventory"] = {fy: to_millions(raw["inventory"].get(fy)) for fy in fiscal_years}

    return_on_capital = {}
    for fy in fiscal_years:
        e = ebitda.get(fy)
        dep = raw["depreciation"].get(fy)
        inv = raw["inventory"].get(fy)
        ppe = raw["ppe"].get(fy)
        denom = (inv or 0) + (ppe or 0)
        if e is not None and dep is not None and denom and denom != 0:
            return_on_capital[fy] = round(((e - dep) / denom) * 100, 1)
        elif e is not None and denom and denom != 0:
            # No depreciation available — use EBITDA (or operating income) as proxy
            return_on_capital[fy] = round((e / denom) * 100, 1)
        else:
            return_on_capital[fy] = None
    metrics["return_on_capital"] = return_on_capital

    return metrics


def build_banking_metrics(raw: Dict[str, Dict[int, Optional[float]]], years: int = 15) -> Dict[str, Dict[int, Optional[float]]]:
    current_year = max(raw["assets"].keys()) if raw["assets"] else 0
    fiscal_years = list(range(current_year - years + 1, current_year + 1))

    metrics: Dict[str, Dict[int, Optional[float]]] = {}
    # Shares / EPS / DPS on one split- and ADS-consistent basis
    bank_basis = _normalize_share_basis(raw, fiscal_years)
    bank_shares = bank_basis["shares"]
    metrics["shares_outstanding"] = {fy: to_millions(bank_shares.get(fy)) for fy in fiscal_years}
    metrics["total_assets"] = {fy: to_millions(raw["assets"].get(fy)) for fy in fiscal_years}
    metrics["loans"] = {fy: to_millions(raw["loans"].get(fy)) for fy in fiscal_years}
    metrics["net_interest_income"] = {fy: to_millions(raw["net_interest_income"].get(fy)) for fy in fiscal_years}
    metrics["noninterest_revenue"] = {fy: to_millions(raw["noninterest_income"].get(fy)) for fy in fiscal_years}
    metrics["noninterest_expense"] = {fy: to_millions(raw["noninterest_expense"].get(fy)) for fy in fiscal_years}
    metrics["net_profit"] = {fy: to_millions(raw["net_income"].get(fy)) for fy in fiscal_years}
    metrics["loan_loss_provision"] = {fy: to_millions(raw["loan_loss_provision"].get(fy)) for fy in fiscal_years}

    total_debt = {}
    for fy in fiscal_years:
        st = raw["short_term_debt"].get(fy) or 0
        lt = raw["long_term_debt"].get(fy) or 0
        total_debt[fy] = to_millions(st + lt) if (st or lt) else None
    metrics["long_term_debt"] = total_debt

    roa = {}
    roe = {}
    for fy in fiscal_years:
        ni = raw["net_income"].get(fy)
        assets = raw["assets"].get(fy)
        equity = raw["stockholders_equity"].get(fy)
        roa[fy] = round(safe_div(ni, assets) * 100, 1) if ni is not None and assets else None
        roe[fy] = round(safe_div(ni, equity) * 100, 1) if ni is not None and equity else None
    metrics["return_on_assets"] = roa
    metrics["return_on_equity"] = roe

    # Items used by the 1-page report (not by BANKING_ROWS).
    metrics["stockholders_equity"] = {
        fy: to_millions(raw.get("stockholders_equity", {}).get(fy)) for fy in fiscal_years
    }
    bank_revenue = {}
    for fy in fiscal_years:
        nii = raw.get("net_interest_income", {}).get(fy)
        nir = raw.get("noninterest_income", {}).get(fy)
        if nii is None and nir is None:
            bank_revenue[fy] = None
        else:
            bank_revenue[fy] = to_millions((nii or 0) + (nir or 0))
    metrics["revenue"] = bank_revenue

    metrics["eps_diluted"] = {fy: round(v, 4) if v is not None else None for fy, v in bank_basis["eps"].items()}

    metrics["capex"] = {
        fy: to_millions(abs(raw["capex"][fy]))
        if raw.get("capex", {}).get(fy) is not None else None
        for fy in fiscal_years
    }
    metrics["cfo"] = {
        fy: to_millions(raw.get("cfo", {}).get(fy)) for fy in fiscal_years
    }
    metrics["dividends_paid"] = {
        fy: to_millions(abs(raw["dividends_paid"][fy]))
        if raw.get("dividends_paid", {}).get(fy) is not None else None
        for fy in fiscal_years
    }
    metrics["dividends_per_share"] = {fy: bank_basis["dps"].get(fy) for fy in fiscal_years}
    metrics["pretax_income"] = {
        fy: to_millions(
            raw.get("income_before_tax", {}).get(fy)
            if raw.get("income_before_tax", {}).get(fy) is not None
            else raw.get("pretax_income", {}).get(fy)
        )
        for fy in fiscal_years
    }

    return metrics


def compute_cagr_table(metrics: Dict[str, Dict[int, Optional[float]]],
                       cagr_rows: List[str]) -> List[Dict[str, Optional[float]]]:
    current_year = max(metrics[cagr_rows[0]].keys()) if cagr_rows and metrics.get(cagr_rows[0]) else 0
    result = []
    for row in cagr_rows:
        series = metrics.get(row, {})
        end_val = series.get(current_year)
        result.append({
            "metric_name": row,
            "cagr_5y": compute_cagr(series.get(current_year - 5), end_val, 5),
            "cagr_10y": compute_cagr(series.get(current_year - 10), end_val, 10),
            "cagr_15y": compute_cagr(series.get(current_year - 15), end_val, 15),
        })
    return result


def format_financial_rows(metrics: Dict[str, Dict[int, Optional[float]]],
                          row_definitions: List[tuple]) -> List[Dict[str, Any]]:
    current_year = max(next(iter(metrics.values())).keys()) if metrics else 0
    fiscal_years = sorted([y for y in range(current_year - 14, current_year + 1)])

    rows = []
    for metric_key, display_name, unit in row_definitions:
        series = metrics.get(metric_key, {})
        values = [series.get(fy) for fy in fiscal_years]
        rows.append({
            "metric_name": display_name,
            "unit": unit,
            "values": [{"year": fy, "value": val} for fy, val in zip(fiscal_years, values)],
        })
    return rows
