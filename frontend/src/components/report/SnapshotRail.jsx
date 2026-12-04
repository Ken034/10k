import { fmtCompact, fmtNum, fmtPct } from './format'

const GROWTH_ROWS = [
  { key: 'eps', label: 'EPS' },
  { key: 'revenue', label: 'Revenue' },
  { key: 'dps', label: 'DPS' },
  { key: 'book', label: 'BVPS' },
  { key: 'net_income', label: 'Net income' },
]

function growthCell(value) {
  if (value === null || value === undefined) return '–'
  const n = Number(value)
  return `${n > 0 ? '+' : ''}${n.toFixed(1)}%`
}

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
  const { quote, valuation, growth } = report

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

      <section className="report-panel">
        <h2>Growth rates</h2>
        <table className="report-mini-table report-growth">
          <thead>
            <tr>
              <th>Metric</th>
              <th>1Y</th>
              <th>3Y</th>
              <th>5Y</th>
              <th>10Y</th>
            </tr>
          </thead>
          <tbody>
            {GROWTH_ROWS.map((row) => {
              const block = growth?.[row.key] || {}
              return (
                <tr key={row.key}>
                  <td>{row.label}</td>
                  <td>{growthCell(block.y1)}</td>
                  <td>{growthCell(block.y3)}</td>
                  <td>{growthCell(block.y5)}</td>
                  <td>{growthCell(block.y10)}</td>
                </tr>
              )
            })}
          </tbody>
        </table>
        <p className="report-note">Geometric CAGR; requires positive endpoints.</p>
      </section>
    </aside>
  )
}