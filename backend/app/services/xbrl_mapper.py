import re
from typing import Dict, List, Optional, Any
from collections import defaultdict
from datetime import datetime

from app.services.exchange_rate_service import get_usd_exchange_rate


TAGS = {
    "regular": {
        "revenue": [
            "Revenues",
            "RevenueFromContractWithCustomerExcludingAssessedTax",
            "SalesRevenueNet",
            "SalesRevenueServicesNet",
            "TotalRevenues",
            "Revenue",
            "RevenueFromContractWithCustomerIncludingAssessedTax",
        ],
        "operating_income": [
            "OperatingIncomeLoss",
            "OperatingIncome",
            "IncomeLossFromOperations",
            "OperatingProfitLoss",
            "ProfitLossFromOperatingActivities",
        ],
        "depreciation_and_amortization": [
            "DepreciationAndAmortization",
            "DepreciationAndAmortisation",
            "Depreciation",
            "DepreciationDepletionAndAmortization",
            "DepreciationAmortizationAndDepletion",
            "DepreciationAndAmortisationExpense",
            "AdjustmentsForDepreciationAndAmortisationExpense",
        ],
        "depreciation": [
            "DepreciationFromPropertyPlantAndEquipment",
            "PropertyPlantAndEquipmentDepreciationExpense",
            "Depreciation",
            "DepreciationAndAmortization",
            "DepreciationDepletionAndAmortization",
            "DepreciationAmortizationAndDepletion",
        ],
        "net_income": ["NetIncomeLoss", "NetIncome", "ProfitLoss", "ProfitLossForPeriod"],
        "income_tax_expense": [
            "IncomeTaxExpenseBenefit",
            "IncomeTaxExpense",
            "IncomeTaxExpenseBenefitContinuingOperations",
            "TaxExpense",
            "IncomeTaxExpenseContinuingOperations",
            "CurrentTaxExpenseIncome",
            "TaxExpenseIncome",
        ],
        "income_before_tax": [
            "IncomeBeforeIncomeTax",
            "IncomeLossFromContinuingOperationsBeforeIncomeTaxes",
            "IncomeLossFromContinuingOperationsBeforeIncomeTaxesExtraordinaryItemsNoncontrollingInterest",
            "IncomeLossFromContinuingOperationsBeforeIncomeTaxesMinorityInterestAndIncomeLossFromEquityMethodInvestments",
            "ProfitLossBeforeTax",
            "ProfitLossFromContinuingOperationsBeforeTax",
        ],
        "interest_expense": [
            "InterestExpense",
            "InterestAndDebtExpense",
            "InterestExpenseOperatingAndNonoperating",
        ],
        "short_term_debt": [
            "ShortTermBorrowings",
            "ShorttermBorrowings",
            "ShortTermDebt",
            "DebtCurrent",
            "CurrentPortionOfLongTermDebt",
            "LongTermDebtCurrent",
            # After the standalone borrowings tags: many filers (auto dealers, retailers)
            # carry no separate short-term borrowings line and report only the current
            # portion of long-term debt and finance leases. Without it the current
            # component reads as missing, and total debt is then withheld entirely.
            "LongTermDebtAndCapitalLeaseObligationsCurrent",
            "LongTermDebtAndLeaseObligationsCurrent",
            "BorrowingsCurrent",
            "CurrentPortionOfBorrowings",
        ],
        "long_term_debt": [
            "LongTermDebt",
            "LongTermDebtNoncurrent",
            "NoncurrentPortionOfLongTermDebt",
            "BorrowingsNoncurrent",
            "NoncurrentBorrowings",
            "LongTermBorrowings",
            "LongtermBorrowings",
            "Borrowings",
            "LongTermDebtAndCapitalLeaseObligations",
            "LongTermDebtAndLeaseObligations",
            "DebtSecurities",
            "DebtSecuritiesNoncurrent",
        ],
        "ppe": [
            "PropertyPlantAndEquipmentNet",
            "PropertyPlantAndEquipmentGross",
            # Ahead of the bare IFRS element: a filer that splits right-of-use assets out
            # (Vodafone from FY2024) tags the combined figure separately, and its older
            # years already included them — mixing the two halves the series for no reason.
            "PropertyPlantAndEquipmentIncludingRightofuseAssets",
            "PropertyPlantAndEquipment",
        ],
        "inventory": [
            "InventoryNet",
            "Inventory",
            "Inventories",
            "EnergyRelatedInventory",
            "InventoryFinishedGoodsAndWorkInProcess",
            "InventoryCrudeOilProductsAndMerchandise",
        ],
        "stockholders_equity": [
            "StockholdersEquity",
            "StockholdersEquityIncludingPortionAttributableToNoncontrollingInterest",
            "Equity",
            "EquityAttributableToOwnersOfParent",
        ],
        "assets": ["Assets"],
        "shares_diluted": [
            "WeightedAverageNumberOfDilutedSharesOutstanding",
            "WeightedAverageNumberOfShareOutstandingAssumingConversion",
            "WeightedAverageNumberOfSharesOutstandingBasic",
            "AdjustedWeightedAverageShares",
        ],
        "eps_diluted": [
            "EarningsPerShareDiluted",
            "DilutedEarningsLossPerShare",
            "DilutedEarningsPerShare",
        ],
        "operating_cash_flow": [
            "NetCashProvidedByUsedInOperatingActivities",
            "NetCashProvidedByUsedInOperatingActivitiesContinuingOperations",
            "CashFlowsOperations",
            "NetCashFromOperatingActivities",
            "CashFlowsFromUsedInOperations",
            "NetCashProvidedByUsedInOperatingActivitiesContinuingOperationsAdjustments",
        ],
        "capex": [
            "PaymentsToAcquirePropertyPlantAndEquipment",
            "PaymentsToAcquireProductiveAssets",
            "PurchaseOfPropertyPlantAndEquipment",
            "PurchaseOfPropertyPlantAndEquipmentClassifiedAsInvestingActivities",
            "PaymentsToAcquireOtherPropertyPlantAndEquipment",
            "PaymentsForCapitalImprovements",
            "PaymentsToAcquirePropertyPlantAndEquipmentAndIntangibleAssets",
            "PurchaseOfPropertyPlantAndEquipmentIntangibleAssetsOtherThanGoodwillInvestmentPropertyAndOtherNoncurrentAssets",
            # Deliberately absent: PaymentsToAcquireIntangibleAssets. A filer whose only
            # investing line is acquired intangibles has not disclosed capex, and reporting
            # that small number as capex would overstate free cash flow by the difference.
            # Also absent: PaymentsToAcquireRealEstate and SegmentExpenditureAdditionToLongLivedAssets.
            # Some filers (Asbury from FY2024) split capital spending this way and disclose no total,
            # so either alone is a partial capex — free cash flow stays unavailable rather than inflated.
        ],
        "dividends_paid": [
            "PaymentsOfDividends",
            "PaymentsOfDividendsCommonStock",
            "DividendsPaidCashFlow",
            "DividendsPaid",
            "PaymentsOfOrdinaryDividends",
        ],
        "cash_and_equivalents": [
            "CashAndCashEquivalentsAtCarryingValue",
            "CashCashEquivalentsAndShortTermInvestments",
            "CashAndCashEquivalents",
            "Cash",
        ],
    },
    "banking": {
        "assets": ["Assets"],
        "loans": [
            "LoansAndLeasesReceivableNetReportedAmount",
            "LoansAndLeasesReceivableNet",
            "LoansReceivableNet",
            "LoansNet",
            "LoansAndLeases",
            "LoansAndLeasesReceivableNetOfDeferredIncome",
            "NotesReceivableGross",
            "FinancingReceivableExcludingAccruedInterestBeforeAllowanceForCreditLoss",
            "FinancingReceivableExcludingAccruedInterestAfterAllowanceForCreditLoss",
            "FinancingReceivableGross",
            "FinancingReceivableNet",
        ],
        "net_interest_income": [
            "NetInterestIncome",
            "InterestIncomeExpenseNet",
            "InterestIncomeExpenseAfterProvisionForLoanLoss",
            "RevenuesNetOfInterestExpense",
        ],
        "deposits": [
            "Deposits",
            "DepositsIncludingAccruedInterest",
            "DepositsExcludingAccruedInterest",
            "InterestBearingDepositLiabilities",
            "DueToCustomers",
        ],
        "noninterest_income": ["NoninterestIncome"],
        "noninterest_expense": ["NoninterestExpense"],
        "loan_loss_provision": [
            "ProvisionForLoanLosses",
            "ProvisionForCreditLosses",
            "ProvisionForLoanAndLeaseLosses",
            "ProvisionForLoanLeaseAndOtherLosses",
            "ProvisionForLoanLossesExpensed",
        ],
        "net_income": ["NetIncomeLoss", "NetIncome"],
        "short_term_debt": ["ShortTermBorrowings", "ShortTermDebt", "DebtCurrent", "CurrentPortionOfLongTermDebt"],
        # JPMorgan stopped tagging plain LongTermDebt after FY2013: its balance-sheet line is
        # now LongTermDebtAndCapitalLeaseObligationsIncludingCurrentMaturities ($401,418M for
        # FY2024, the figure in its own statements). Left out, the row was empty for every
        # year shown and total debt was withheld with it. This variant is only offered to
        # banks, because a bank's short-term borrowings are fed funds and repo — a separate
        # line — whereas a corporate filer's short-term row is often the current portion of
        # the same debt, where adding a combined figure would count that portion twice.
        "long_term_debt": [
            "LongTermDebt",
            "LongTermDebtNoncurrent",
            "LongTermDebtAndCapitalLeaseObligationsIncludingCurrentMaturities",
            "LongTermDebtAndLeaseObligationsIncludingCurrentMaturities",
        ],
        "stockholders_equity": [
            "StockholdersEquity",
            "StockholdersEquityIncludingPortionAttributableToNoncontrollingInterest",
        ],
        "shares_diluted": [
            "WeightedAverageNumberOfDilutedSharesOutstanding",
            "WeightedAverageNumberOfShareOutstandingAssumingConversion",
            "AdjustedWeightedAverageShares",
        ],
    },
    "insurance": {
        "assets": ["Assets"],
        "loans": [
            "LoansAndLeasesReceivableNet",
            "LoansReceivableNet",
            "LoansNet",
            "LoansAndLeasesReceivableNetOfDeferredIncome",
            "NotesReceivableGross",
            "FinancingReceivableExcludingAccruedInterestBeforeAllowanceForCreditLoss",
            "FinancingReceivableExcludingAccruedInterestAfterAllowanceForCreditLoss",
            "FinancingReceivableGross",
            "FinancingReceivableNet",
        ],
        "net_interest_income": ["NetInterestIncome"],
        # Tag names verified against real filers: Travelers (P&C) and MetLife
        # (life) both report PremiumsEarnedNet, NetInvestmentIncome,
        # PolicyholderBenefitsAndClaimsIncurredNet and BenefitsLossesAndExpenses.
        "premiums_earned": [
            "PremiumsEarnedNet",
            "PremiumsEarnedGross",
            "PremiumsEarned",
            "SupplementaryInsuranceInformationPremiumRevenue",
        ],
        "insurance_revenue": ["InsuranceRevenue"],
        "investment_income": [
            "NetInvestmentIncome",
            "InvestmentIncomeNet",
            "InvestmentIncomeOperating",
        ],
        "incurred_claims": [
            "PolicyholderBenefitsAndClaimsIncurredNet",
            "SupplementaryInsuranceInformationBenefitsClaimsLossesAndSettlementExpense",
            "InsuranceLossesAndLossAdjustmentExpensesNetOfRecoveries",
        ],
        "benefits_losses_and_expenses": [
            "BenefitsLossesAndExpenses",
            "LossesBenefitsAndExpensesNet",
        ],
        "noninterest_income": ["NoninterestIncome"],
        "noninterest_expense": ["NoninterestExpense"],
        "loan_loss_provision": [
            "ProvisionForLoanLosses",
            "ProvisionForCreditLosses",
            "ProvisionForLoanAndLeaseLosses",
            "ProvisionForLoanLeaseAndOtherLosses",
            "ProvisionForLoanLossesExpensed",
        ],
        "net_income": ["NetIncomeLoss", "NetIncome"],
        "short_term_debt": ["ShortTermBorrowings", "ShortTermDebt", "DebtCurrent"],
        "long_term_debt": ["LongTermDebt", "LongTermDebtNoncurrent"],
        "stockholders_equity": [
            "StockholdersEquity",
            "StockholdersEquityIncludingPortionAttributableToNoncontrollingInterest",
        ],
        "shares_diluted": [
            "WeightedAverageNumberOfDilutedSharesOutstanding",
            "WeightedAverageNumberOfShareOutstandingAssumingConversion",
            "AdjustedWeightedAverageShares",
        ],
    },
}


# Metrics shared by every sector template. Added with setdefault so the
# existing per-sector lists keep priority.
_EXTRA_TAGS: Dict[str, List[str]] = {
    "eps_diluted": [
        "EarningsPerShareDiluted",
        "DilutedEarningsLossPerShare",
        "DilutedEarningsPerShare",
    ],
    "dividends_per_share": [
        "CommonStockDividendsPerShareDeclared",
        "CommonStockDividendsPerShareCashPaid",
        "DividendsPerShare",
    ],
    "dividends_paid": [
        "PaymentsOfDividendsCommonStock",
        "PaymentsOfDividends",
        "DividendsCommonStockCash",
    ],
    "capex": [
        "PaymentsToAcquirePropertyPlantAndEquipment",
        "PaymentsToAcquireProductiveAssets",
        "PaymentsToAcquirePropertyPlantAndEquipmentAndIntangibleAssets",
        "PurchaseOfPropertyPlantAndEquipmentClassifiedAsInvestingActivities",
    ],
    "cfo": [
        "NetCashProvidedByUsedInOperatingActivities",
        "NetCashProvidedByUsedInOperatingActivitiesContinuingOperations",
    ],
    "gross_profit": ["GrossProfit"],
    "pretax_income": [
        "IncomeLossFromContinuingOperationsBeforeIncomeTaxes",
        "IncomeBeforeIncomeTax",
        "ProfitLossBeforeTax",
    ],
}

for _sector_tags in TAGS.values():
    for _key, _tags in _EXTRA_TAGS.items():
        _sector_tags.setdefault(_key, _tags)


TAG_FALLBACKS: Dict[str, Dict[str, List[str]]] = {
    "loans": {
        "include": ["Loan", "FinancingReceivable", "NotesReceivable"],
        "exclude": ["Payment", "Proceed", "Sale", "Purchase", "Origination",
                     "Transfer", "Gain", "Loss", "Interest", "Securities",
                     "Deferred", "Write", "Recovery", "Individually",
                     "PurchaseCredit", "Disposal", "Fair", "Allowance",
                     "Accumulated", "Collateral", "Offset", "Restriction"],
        "exclude_starts": ["SecuritiesLoan"],
        "prefer": ["Net", "Gross", "BeforeAllowance", "AfterAllowance"],
    },
    "ppe": {
        "include": ["PropertyPlantAndEquipment"],
        # A balance-sheet measure must never be filled from a cash-flow line, a disposal
        # gain/loss, or the gross carrying amount of assets already fully depreciated.
        "exclude": ["Payment", "Proceed", "Tax", "Impairment", "Repair",
                     "Maintenance", "Acquisition", "ConstructionInProgress",
                     "Purchase", "FullyDepreciated", "Loss", "Gain", "Dispos"],
        # Tags excluded if they START with any of these (dep/amortization sub-items)
        "exclude_starts": ["AccumulatedDepreciation", "AccumulatedDepletion",
                           "AccumulatedAmortization", "Depreciation", "Depletion",
                           "Amortization"],
        "prefer": ["Net", "After"],
    },
    "inventory": {
        "include": ["Inventor"],
        "exclude": ["LIFO", "IncreaseDecrease", "Effect", "Reserve", "Adjustment",
                     "WriteDown", "Obsolescence", "Disclosure"],
        "exclude_starts": [],
        "prefer": ["Net"],
    },
    "long_term_debt": {
        "include": ["LongTermDebt"],
        # "Maturit" already rules out the combined including-current-maturities figure.
        # The spellings below rule out the current portion, which is the short-term row's
        # input: reading it as the noncurrent balance reported the same money twice, once
        # in each row, and left total debt far below the filer's own. A bare "current"
        # exclude cannot be used because matching is case-insensitive and would also drop
        # LongTermDebtNoncurrent, the tag this rule prefers.
        "exclude": ["Maturit", "Proceed", "Repayment", "Issuance", "Interest",
                     "Fair", "Discount", "Premium", "Gain", "Loss", "Restriction",
                     "CurrentPortion", "ObligationsCurrent", "LongTermDebtCurrent",
                     "BorrowingsCurrent"],
        "exclude_starts": [],
        "prefer": ["Noncurrent"],
    },
    "operating_income": {
        "include": ["OperatingIncome", "OperatingProfit", "IncomeFromOperation"],
        "exclude": ["Tax", "Noncontrolling", "Extraordinary", "Discontinued",
                     "Foreign", "Domestic"],
        "exclude_starts": [],
        "prefer": ["Loss"],
    },
    "short_term_debt": {
        "include": ["DebtCurrent", "ShortTermDebt", "ShortTermBorrow"],
        "exclude": ["Interest", "Fair", "Gain", "Loss"],
        "exclude_starts": [],
        "prefer": [],
    },
}


def _discover_tags(facts: Dict[str, Any], metric_name: str) -> List[str]:
    """Dynamically discover XBRL tags for a metric based on keyword patterns.
    This handles companies that use non-standard or renamed XBRL tag names."""
    config = TAG_FALLBACKS.get(metric_name)
    if not config:
        return []

    include_keywords = config.get("include", [])
    exclude_keywords = config.get("exclude", [])
    exclude_starts = config.get("exclude_starts", [])
    prefer_keywords = config.get("prefer", [])

    discovered = []
    for ns in ["us-gaap", "ifrs-full"]:
        ns_facts = facts.get("facts", {}).get(ns, {})
        for tag in ns_facts:
            tag_lower = tag.lower()
            # Must match at least one include keyword
            if not any(kw.lower() in tag_lower for kw in include_keywords):
                continue
            # Must NOT contain any exclude keyword
            if any(kw.lower() in tag_lower for kw in exclude_keywords):
                continue
            # Must NOT start with any exclude_starts keyword
            if any(tag_lower.startswith(kw.lower()) for kw in exclude_starts):
                continue
            discovered.append(tag)

    # Sort: prefer tags containing preferred keywords first
    def sort_key(t):
        t_lower = t.lower()
        score = 0
        for kw in prefer_keywords:
            if kw.lower() in t_lower:
                score -= 10
        # Prefer shorter tag names (more standard/concise)
        score += len(t)
        return score

    discovered.sort(key=sort_key)
    # Deduplicate across namespaces (same tag name from us-gaap and ifrs-full)
    seen = set()
    unique = []
    for t in discovered:
        if t not in seen:
            seen.add(t)
            unique.append(t)
    return unique


def _is_annual_entry(entry: Dict[str, Any]) -> bool:
    """Return True if the entry represents an annual (FY) value."""
    start = entry.get("start")
    end = entry.get("end")
    fp = (entry.get("fp") or "").upper()

    # The filing's fiscal period is authoritative: a 10-K/20-F reports its
    # balance sheet as of the fiscal year end even when that date falls in a
    # calendar Q1-Q3 (e.g. Apple's FY2026 ends in September, frame CY2026Q3I).
    if fp == "FY":
        if start and end:
            try:
                duration_days = (
                    datetime.strptime(end, "%Y-%m-%d") - datetime.strptime(start, "%Y-%m-%d")
                ).days
            except ValueError:
                return False
            return duration_days > 300
        # Instant facts tagged FY: the frame quarter must contain the end date.
        # Quarterly dividend instants mislabeled fp=FY (e.g. BAC frame CY2017Q4I
        # with end 2018-01-31) fail this and must not pose as annual values.
        frame = entry.get("frame") or ""
        m = re.match(r"CY(\d{4})Q([1-4])", frame)
        if m and end:
            try:
                end_dt = datetime.strptime(end, "%Y-%m-%d")
            except ValueError:
                return True
            if (end_dt.year, (end_dt.month - 1) // 3 + 1) != (int(m.group(1)), int(m.group(2))):
                return False
        return True
    if fp:
        return False

    # No fiscal period recorded — fall back to the frame label.
    frame = entry.get("frame") or ""
    if frame and any(q in frame for q in ("Q1", "Q2", "Q3")):
        return False
    if start and end:
        try:
            start_dt = datetime.strptime(start, "%Y-%m-%d")
            end_dt = datetime.strptime(end, "%Y-%m-%d")
            duration_days = (end_dt - start_dt).days
            return duration_days > 300
        except ValueError:
            return False
    # Instant facts (balance sheet) without quarterly marker are treated as annual
    return True


def _entry_fiscal_year(entry: Dict[str, Any]) -> Optional[int]:
    """The fiscal year a fact belongs to: the calendar year its period ends in.

    SEC's CY frame cannot be used: it is assigned by the calendar year holding most of
    the period, so the year ending 2026-04-30 is framed CY2025, and labelling a filer's
    own fiscal 2026 as 2025 shifts every flow figure a year away from the balance-sheet
    figures beside it. The end date is the one thing every fiscal calendar agrees on —
    it names the year the way the filer does, whether that ends in April, September or
    the January after the frame year.
    """
    end = entry.get("end")
    if end:
        try:
            return datetime.strptime(end, "%Y-%m-%d").year
        except ValueError:
            pass

    frame = entry.get("frame") or ""
    m = re.search(r"(?:CY|FY)(\d{4})", frame)
    return int(m.group(1)) if m else None


def _pick_annual_entry(entries: List[Dict[str, Any]], fiscal_year: int) -> Optional[Dict[str, Any]]:
    """Pick the best annual entry for a fiscal year."""
    candidates = []
    for entry in entries:
        if not _is_annual_entry(entry):
            continue
        fy = _entry_fiscal_year(entry)
        if fy != fiscal_year:
            continue
        score = 0
        if entry.get("fp") == "FY":
            score += 100
        if entry.get("form") in ("10-K", "20-F"):
            score += 50
        try:
            filed_dt = datetime.strptime(entry.get("filed", ""), "%Y-%m-%d")
            score += filed_dt.toordinal()
        except ValueError:
            pass
        candidates.append((score, entry))

    if not candidates:
        return None
    candidates.sort(key=lambda x: x[0], reverse=True)
    return candidates[0][1]


def _pick_annual_value(entries: List[Dict[str, Any]], fiscal_year: int) -> Optional[float]:
    """Pick the best annual value for a fiscal year."""
    entry = _pick_annual_entry(entries, fiscal_year)
    if entry is None:
        return None
    return float(entry.get("val"))


def _get_tag_values(facts: Dict[str, Any], tag: str, unit_preferences: List[str]) -> List[Dict[str, Any]]:
    namespaces = ["us-gaap", "ifrs-full"]
    for ns in namespaces:
        ns_facts = facts.get("facts", {}).get(ns, {})
        tag_data = ns_facts.get(tag)
        if not tag_data:
            continue
        units = tag_data.get("units", {})
        for unit in unit_preferences:
            if unit in units:
                return units[unit]
    return []


def _is_currency_unit(unit: str) -> bool:
    """True for a monetary XBRL unit, which SEC writes as an ISO code such as KZT."""
    code = unit.split("/")[0]
    return len(code) == 3 and code.isalpha() and code.isupper()


def detect_reporting_currency(facts: Dict[str, Any]) -> Optional[str]:
    """The currency the filer's own financial statements are stated in.

    COMLB29 converts non-USD facts to USD for display, so the source currency cannot be
    recovered from the converted figures. Reading it off a primary concept keeps a foreign
    private issuer such as Kaspi.kz (KZT) from being reported as if it filed in USD.
    """
    primary_tags = [
        "Revenues",
        "RevenueFromContractWithCustomerExcludingAssessedTax",
        "Revenue",
        "NetIncomeLoss",
        "ProfitLoss",
    ]
    for tag in primary_tags:
        currencies = {
            unit.split("/")[0]
            for unit in _get_all_tag_units(facts, tag)
            if _is_currency_unit(unit)
        }
        if len(currencies) == 1:
            return currencies.pop()
    return None


def _get_all_tag_units(facts: Dict[str, Any], tag: str) -> Dict[str, List[Dict[str, Any]]]:
    """Return all available {unit: entries} for a tag across namespaces."""
    all_units: Dict[str, List[Dict[str, Any]]] = {}
    namespaces = ["us-gaap", "ifrs-full"]
    for ns in namespaces:
        ns_facts = facts.get("facts", {}).get(ns, {})
        tag_data = ns_facts.get(tag)
        if not tag_data:
            continue
        units = tag_data.get("units", {})
        for unit, entries in units.items():
            if unit not in all_units:
                all_units[unit] = entries
    return all_units


async def _extract_metric(facts: Dict[str, Any], tag_candidates: List[str], fiscal_years: List[int],
                          unit_preferences: List[str]) -> Dict[int, Optional[float]]:
    # First pass: merge values from preferred units (USD first)
    merged: Dict[int, Optional[float]] = {fy: None for fy in fiscal_years}
    for tag in tag_candidates:
        entries = _get_tag_values(facts, tag, unit_preferences)
        if not entries:
            continue
        for fy in fiscal_years:
            if merged[fy] is not None:
                continue
            val = _pick_annual_value(entries, fy)
            if val is not None:
                merged[fy] = val
        if all(v is not None for v in merged.values()):
            break

    # Second pass: if USD is missing, try to convert from local currency
    missing_years = [fy for fy in fiscal_years if merged[fy] is None]
    if missing_years:
        for tag in tag_candidates:
            all_units = _get_all_tag_units(facts, tag)
            for unit, entries in all_units.items():
                # Skip already-tried preferred units and non-currency units
                if unit in unit_preferences or unit in ("shares",):
                    continue
                # Extract currency code from unit (e.g. "EUR", "USD", "GBP")
                currency = unit.split("/")[0]
                if currency == "USD":
                    continue
                for fy in missing_years:
                    if merged[fy] is not None:
                        continue
                    entry = _pick_annual_entry(entries, fy)
                    if entry is None:
                        continue
                    end_date = entry.get("end")
                    if not end_date:
                        continue
                    rate = await get_usd_exchange_rate(end_date, currency)
                    if rate is None:
                        continue
                    val = float(entry.get("val"))
                    merged[fy] = val * rate
            if all(merged[fy] is not None for fy in fiscal_years):
                break

    return merged


async def extract_raw_metrics(facts: Dict[str, Any], sector_bucket: str, years: int = 15) -> Dict[str, Dict[int, Optional[float]]]:
    current_year = datetime.now().year
    # Include current year to capture filings for non-calendar FY companies
    # (e.g. VOD FY2026 ends Mar 2026 but is filed in 2026)
    fiscal_years = list(range(current_year - years, current_year + 1))

    tags = TAGS.get(sector_bucket, TAGS["regular"])
    unit_preferences = ["USD", "USD/shares"]
    share_units = ["shares", "USD/shares"]

    result = {}
    for metric_name, tag_candidates in tags.items():
        if metric_name == "shares_diluted":
            units = share_units
        elif metric_name == "eps_diluted":
            units = ["USD/shares", "USD"]
        else:
            units = unit_preferences

        result[metric_name] = await _extract_metric(facts, tag_candidates, fiscal_years, units)

        # Dynamic fallback: if hardcoded tags didn't find data, discover tags by keyword
        missing_years = [fy for fy in fiscal_years if result[metric_name].get(fy) is None]
        if missing_years and metric_name in TAG_FALLBACKS:
            discovered = _discover_tags(facts, metric_name)
            # Only try discovered tags not already in the hardcoded list
            new_tags = [t for t in discovered if t not in tag_candidates]
            if new_tags:
                fallback = await _extract_metric(facts, new_tags, fiscal_years, units)
                known = [v for v in result[metric_name].values() if v is not None]
                median_known = sorted(known)[len(known) // 2] if known else None
                for fy in missing_years:
                    val = fallback.get(fy)
                    if result[metric_name].get(fy) is None and val is not None:
                        # Keyword discovery can land on tiny sub-item tags (e.g. AXP
                        # card-member loans are dimension-qualified and absent from
                        # companyfacts); reject values orders of magnitude off.
                        if metric_name == "loans" and median_known and not (
                            0.2 * median_known <= val <= 5 * median_known
                        ):
                            continue
                        result[metric_name][fy] = val

    # Trim trailing years with no data from the right edge.
    # This handles both calendar and non-calendar FY companies:
    # - Calendar FY (e.g. AAPL): if current year data isn't filed yet, trim it
    # - Non-calendar FY (e.g. VOD ending Mar 31): correctly-mapped FY data is kept,
    #   only years beyond the latest available data are removed.
    # The right edge is the latest year any metric was retrieved for, because a
    # bank has no revenue line and would otherwise keep an empty future column.
    max_fy_with_data = 0
    for metric_data in result.values():
        for fy, val in metric_data.items():
            if val is not None and fy > max_fy_with_data:
                max_fy_with_data = fy

    if max_fy_with_data > 0 and max_fy_with_data < fiscal_years[-1]:
        # Trim years beyond the latest data point
        trimmed_years = [fy for fy in fiscal_years if fy <= max_fy_with_data]
        trimmed = {}
        for metric_name, metric_data in result.items():
            trimmed[metric_name] = {fy: metric_data.get(fy) for fy in trimmed_years}
        result = trimmed

    return result


def extract_latest_cover_shares(facts: Dict[str, Any]) -> Optional[float]:
    """Latest shares outstanding from the filing cover page (dei), not weighted average.

    Multi-class issuers report one fact per class; we sum the values that share the
    newest period end. Duplicate entries for the same accession/period/value are
    collapsed first so quarterly repetitions do not inflate the count.
    """
    root = facts.get("facts", {})
    best: Optional[tuple] = None
    for ns, tag in (
        ("dei", "EntityCommonStockSharesOutstanding"),
        ("us-gaap", "CommonStockSharesOutstanding"),
    ):
        entries = root.get(ns, {}).get(tag, {}).get("units", {}).get("shares", [])
        by_period: Dict[str, set] = defaultdict(set)
        for entry in entries:
            end = entry.get("end")
            val = entry.get("val")
            if not end or not isinstance(val, (int, float)) or val <= 0:
                continue
            by_period[end].add((entry.get("accn"), float(val)))
        if not by_period:
            continue
        latest_end = max(by_period)
        values = [v for _, v in by_period[latest_end]]
        if values:
            total = sum(values)
            if best is None or latest_end > best[0]:
                best = (latest_end, total)
    return best[1] if best else None
