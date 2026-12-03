import { fmtCompact, fmtNum, fmtPct, fmtPrice, fmtSignedPct } from './format'

function Stat({ label, value, hint }) {
  return (
    <div className="report-stat">
      <span>{label}</span>
      <strong>{value}</strong>
      {hint ? <em>{hint}</em> : null}
    </div>
  )
}

export default function SnapshotRail({ report }) {
  const { quote, valuation, meta } = report
  const target = valuation.target || {}
  const scenarios = valuation.scenarios || {}
  const assumptions = valuation.assumptions || {}

  const rating = target.rating
  const ratingClass = rating ? `rating-${rating}` : 'rating-none'

  return (
    <aside className="report-rail report-rail-left">
      <section className="report-panel">
        <h2>Valuation snapshot</h2>
        <div className="report-stat-grid">
          <Stat label="P/E" value={fmtNum(valuation.pe, 1)} hint={`EPS ${fmtNum(quote.eps_ttm, 2)}`} />
          <Stat label="P/B" value={fmtNum(valuation.pb, 2)} hint={`BVPS ${fmtNum(quote.book_value_per_share, 2)}`} />
          <Stat label="P/S" value={fmtNum(valuation.ps, 2)} />
          <Stat label="Div yield" value={fmtPct(valuation.dividend_yield)} hint={`DPS ${fmtNum(quote.dps_ttm, 2)}`} />
          <Stat label="Earn. yield" value={fmtPct(valuation.earnings_yield)} />
          <Stat label="Beta" value={fmtNum(quote.beta, 2)} />
          <Stat
            label="Shares out."
            value={quote.shares_outstanding ? fmtCompact(quote.shares_outstanding, '') : '–'}
          />
        </div>
      </section>

      <section className={`report-panel report-rating ${ratingClass}`}>
        <h2>Our rating</h2>
        <div className="report-rating-head">
          <div className="report-rating-score">{rating ?? '—'}</div>
          <div>
            <div className="report-rating-label">{target.rating_label || 'Not rated'}</div>
            <div className="report-rating-return">
              3-yr annualized TSR {fmtSignedPct(target.annualized_return_pct)}
            </div>
            <div className="report-rating-confidence">Confidence: {target.confidence || '—'}</div>
          </div>
        </div>
        {target.rating_reason ? (
          <p className="report-rating-reason">{target.rating_reason}</p>
        ) : (
          <p className="report-rating-reason">
            Model blend of historical EPS growth, a Gordon-growth P/E band and dividends.
          </p>
        )}
        <div className="report-scale">1 Top Pick · 2 Attractive · 3 Neutral · 4 Cautious · 5 Avoid</div>
      </section>

      <section className="report-panel">
        <h2>3-year target range</h2>
        <div className="report-target">
          <div>
            <span>Low</span>
            <strong>{fmtPrice(target.low)}</strong>
          </div>
          <div className="report-target-mid">
            <span>Base</span>
            <strong>{fmtPrice(target.mid)}</strong>
          </div>
          <div>
            <span>High</span>
            <strong>{fmtPrice(target.high)}</strong>
          </div>
        </div>
        <p className="report-note">
          {meta.trading_currency} · P/E band {fmtNum(valuation.pe_band_model?.[0], 1)}–
          {fmtNum(valuation.pe_band_model?.[1], 1)} (fair {fmtNum(assumptions.pe_fair, 1)})
        </p>
      </section>

      <section className="report-panel">
        <h2>Scenario assumptions</h2>
        <table className="report-mini-table">
          <thead>
            <tr>
              <th>Scenario</th>
              <th>EPS g</th>
              <th>3y EPS</th>
              <th>Price</th>
            </tr>
          </thead>
          <tbody>
            {['bear', 'base', 'bull'].map((key) => (
              <tr key={key} className={key === 'base' ? 'is-base' : ''}>
                <td className="cap">{key}</td>
                <td>{fmtSignedPct(scenarios[key]?.growth_pct)}</td>
                <td>{fmtNum(scenarios[key]?.eps, 2)}</td>
                <td>{fmtPrice(scenarios[key]?.price)}</td>
              </tr>
            ))}
          </tbody>
        </table>
        <p className="report-note">
          Payout {fmtPct(assumptions.payout_used_pct, 0)}
          {assumptions.payout_assumed ? ' (assumed)' : ''} · Terminal g{' '}
          {fmtPct(assumptions.terminal_growth_pct, 0)}
        </p>
      </section>
    </aside>
  )
}
