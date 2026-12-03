from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.ext.asyncio import AsyncSession
from typing import List, Optional
from datetime import datetime, timezone
from pydantic import BaseModel
import asyncio

from app.database import get_db
from app.models.pydantic_models import CompanyDetailResponse, CompanyProfile, FinancialRow, YearlyValue, QualitativeSection
from app.services.company_service import get_company_detail, get_company_report_inputs
from app.services.sec_client import search_companies
from app.services.asian_stock_service import is_asian_ticker, fetch_asian_stock, search_asian_companies
from app.services.market_data_service import get_quote
from app.services.exchange_rate_service import get_usd_exchange_rate
from app.services.report_service import (
    build_asia_report,
    build_us_report,
    fiscal_years_from_metrics,
    series_from_metrics,
)

router = APIRouter(prefix="/api/company", tags=["company"])


class AsianCompanyProfile(BaseModel):
    name: str
    ticker: str
    exchange: str
    currency: str


class AsianCompanyResponse(BaseModel):
    profile: AsianCompanyProfile
    market_cap: Optional[float] = None
    financial_table: List[FinancialRow]
    cagr_table: List = []
    qualitative: Optional[QualitativeSection] = None
    latest_filing_date: Optional[str] = None
    latest_fiscal_year: Optional[int] = None


@router.get("/search")
async def search_company(q: str = Query(..., min_length=1, description="Search query")):
    """Search companies by name or ticker - includes SEC, HK, and China stocks."""
    results = []
    
    # Search SEC companies
    sec_results = await search_companies(q, limit=10)
    if isinstance(sec_results, dict):
        results.extend(sec_results.get("results", []))
    elif isinstance(sec_results, list):
        results.extend(sec_results)
    
    # Always search Asian companies (by ticker or name)
    asian_results = search_asian_companies(q, limit=5)
    results.extend(asian_results)
    
    return {"results": results[:15]}


@router.get("/{ticker}")
async def read_company(ticker: str, db: AsyncSession = Depends(get_db)):
    """Get company financial data - supports SEC (US), HKEX, and China stocks."""
    
    # Check if it's an Asian stock first
    if is_asian_ticker(ticker):
        # Run blocking AKShare calls in executor to avoid blocking event loop
        data = await asyncio.get_event_loop().run_in_executor(
            None, fetch_asian_stock, ticker, 10
        )
        if data:
            # Convert to response format matching frontend expectations
            financial_rows = [
                FinancialRow(
                    metric_name=row["metric_name"],
                    values=[YearlyValue(year=v["year"], value=v["value"]) for v in row["values"]],
                    unit=row.get("unit"),
                )
                for row in data.get("financial_table", [])
            ]
            
            return {
                "profile": {
                    "cik": data["profile"]["ticker"],
                    "ticker": data["profile"]["ticker"],
                    "name": data["profile"]["name"],
                    "sic": None,
                    "sector_bucket": "regular",
                    "exchange": data["profile"]["exchange"],
                    "currency": data["profile"]["currency"],
                },
                "latest_filing_date": None,
                "latest_fiscal_year": None,
                "market_cap": data.get("market_cap"),
                "qualitative": {"history_and_development": "", "mdna_analysis": ""},
                "financial_table": [row.dict() for row in financial_rows],
                "cagr_table": [],
            }
        else:
            raise HTTPException(
                status_code=404,
                detail=f"No financial data available for '{ticker.upper()}'. Please check the ticker format (e.g., 0700.HK for Tencent, 600519.SS for Moutai)."
            )
    
    # Otherwise, use SEC data
    detail = await get_company_detail(db, ticker)
    if not detail:
        raise HTTPException(
            status_code=404,
            detail=f"No public financial data available for '{ticker.upper()}'. This may be a private company or one that doesn't file 10-K/20-F reports with the SEC."
        )
    return detail


def _valid_currency(code: Optional[str]) -> Optional[str]:
    if not code:
        return None
    code = str(code).strip().upper()
    return code if len(code) == 3 and code.isalpha() else None


async def _fx_to_trading(
    reporting: Optional[str], trading: Optional[str], as_of: Optional[str]
) -> Optional[float]:
    """Units of trading currency per 1 unit of reporting currency."""
    reporting = _valid_currency(reporting)
    trading = _valid_currency(trading)
    if not reporting or not trading:
        return None
    if reporting == trading:
        return 1.0
    date_str = (as_of or datetime.now(timezone.utc).isoformat())[:10]
    rep_usd, trade_usd = await asyncio.gather(
        get_usd_exchange_rate(date_str, reporting),
        get_usd_exchange_rate(date_str, trading),
    )
    if rep_usd and trade_usd:
        return rep_usd / trade_usd
    return None


@router.get("/{ticker}/report")
async def read_company_report(ticker: str, db: AsyncSession = Depends(get_db)):
    """Compact 1-page equity report payload (meta/quote/history/growth/valuation)."""
    loop = asyncio.get_event_loop()

    if is_asian_ticker(ticker):
        data = await loop.run_in_executor(None, fetch_asian_stock, ticker, 10)
        if not data:
            raise HTTPException(
                status_code=404,
                detail=f"No financial statements available for '{ticker.upper()}'. Please check the ticker format (e.g., 0700.HK for Tencent, 600519.SS for Moutai)."
            )
        quote = await loop.run_in_executor(None, get_quote, ticker)
        profile = data.get("profile") or {}
        trading = profile.get("currency") or quote.get("trading_currency")
        reporting = data.get("reporting_currency") or quote.get("reporting_currency") or trading
        fx = await _fx_to_trading(reporting, trading, quote.get("as_of"))
        return build_asia_report(
            ticker=ticker,
            data=data,
            quote=quote,
            fx_to_trading=fx,
        )

    inputs = await get_company_report_inputs(db, ticker)
    if inputs is None:
        raise HTTPException(
            status_code=404,
            detail=f"No public financial data available for '{ticker.upper()}'. This may be a private company or one that doesn't file 10-K/20-F reports with the SEC."
        )
    company, metrics_map = inputs
    years = fiscal_years_from_metrics(metrics_map)
    series = series_from_metrics(metrics_map, years)
    has_statements = any(
        value is not None
        for key in ("revenue", "net_income", "total_assets", "net_interest_income")
        for value in series.get(key, [])
    )
    if not has_statements:
        raise HTTPException(
            status_code=404,
            detail=f"No financial statements available for '{ticker.upper()}'."
        )

    quote = await loop.run_in_executor(None, get_quote, ticker)
    trading = quote.get("trading_currency") or "USD"
    reporting = quote.get("reporting_currency") or trading
    fx = await _fx_to_trading(reporting, trading, quote.get("as_of"))
    return build_us_report(
        ticker=ticker,
        name=company.name,
        exchange=(quote.get("exchange") or "US"),
        sector_bucket=company.sector_bucket or "regular",
        metrics_map=metrics_map,
        quote=quote,
        trading_currency=trading,
        reporting_currency=reporting,
        fx_to_trading=fx,
    )
