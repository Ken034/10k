import { clampText } from './format'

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

export default function DetailRail({ report }) {
  const { growth, business, footnotes, missing, missing_fields, meta } = report
  const missingList = (missing_fields || []).filter((key) => key !== 'note')

  return (
    <aside className="report-rail report-rail-right">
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

      <section className="report-panel report-business">
        <h2>Business</h2>
        {business?.summary ? (
          <p>{clampText(business.summary, 1100)}</p>
        ) : (
          <p className="muted">No business summary available from the quote source.</p>
        )}
        <div className="report-kv">
          <span>Industry</span>
          <strong>{business?.industry || '–'}</strong>
        </div>
        <div className="report-kv">
          <span>Employees</span>
          <strong>{business?.employees ? business.employees.toLocaleString('en-US') : '–'}</strong>
        </div>
        <div className="report-kv">
          <span>Website</span>
          <strong className="report-website">{business?.website || '–'}</strong>
        </div>
      </section>

      {missingList.length > 0 ? (
        <section className="report-panel report-missing">
          <h2>Data notes ({missingList.length})</h2>
          <ul>
            {missingList.map((key) => (
              <li key={key}>
                <strong>{key.replace(/_/g, ' ')}</strong>: {missing?.[key] || 'Unavailable from the data source.'}
              </li>
            ))}
          </ul>
          <p className="report-note">
            Missing values are returned as null, not estimated. Partial reports remain available as long as
            statements exist.
          </p>
        </section>
      ) : null}

      <section className="report-panel report-footnotes">
        <h2>Footnotes</h2>
        <ol>
          {(footnotes || []).map((note, index) => (
            <li key={index}>{note}</li>
          ))}
        </ol>
        <p className="report-disclaimer">
          Prepared from public filings and Yahoo Finance quotes. Figures are in{' '}
          {meta.reporting_currency} unless stated; prices in {meta.trading_currency}. Model outputs are
          estimates, not investment advice. Rating scale and layout are COMLB&apos;s own and are not
          affiliated with Value Line; no Value Line logo, trade dress or ranking names are used.
        </p>
      </section>
    </aside>
  )
}
