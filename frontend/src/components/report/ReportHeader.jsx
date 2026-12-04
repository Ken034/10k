import { fmtCompact, fmtPrice, fmtDate } from './format'

export default function ReportHeader({ report }) {
  const { meta, quote } = report
  const spread =
    quote.week52_low != null && quote.week52_high != null
      ? `${fmtPrice(quote.week52_low)} – ${fmtPrice(quote.week52_high)}`
      : '–'

  return (
    <header className="report-header">
      <div className="report-title">
        <div className="report-kicker">
          Equity Research · One-Page Report
          {meta.partial ? <span className="report-badge">Partial data</span> : null}
        </div>
        <h1>{meta.name}</h1>
        <div className="report-subtitle">
          <span>{meta.exchange || '—'}</span>
          <span className="report-dot">·</span>
          <span className="report-ticker">{meta.ticker}</span>
          <span className="report-dot">·</span>
          <span className="report-sector">{meta.sector_label || (meta.sector === 'bank' ? 'Financials' : 'Industrials')}</span>
        </div>
      </div>

      <div className="report-metric">
        <label>Price ({meta.trading_currency})</label>
        <strong>{fmtPrice(quote.price)}</strong>
        <small>as of {fmtDate(quote.as_of)}</small>
      </div>

      <div className="report-metric">
        <label>Market cap</label>
        <strong>{fmtCompact(quote.market_cap, meta.trading_currency)}</strong>
        <small>{meta.trading_currency}</small>
      </div>

      <div className="report-metric">
        <label>52-week range</label>
        <strong className="report-range">{spread}</strong>
        <small>{meta.trading_currency}</small>
      </div>

      <div className="report-metric">
        <label>Statement currency</label>
        <strong>{meta.reporting_currency}</strong>
        <small>
          {meta.reporting_currency === meta.trading_currency
            ? 'Price and statements aligned'
            : `FX 1 ${meta.reporting_currency} = ${meta.fx_to_trading ?? '—'} ${meta.trading_currency}`}
        </small>
      </div>
    </header>
  )
}
