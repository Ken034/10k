import { fmtMillions, fmtNum, fmtPct, fmtPrice } from './format'

const INDUSTRIAL_INCOME = [
  { label: 'Revenue', source: 'income', key: 'revenue', kind: 'money' },
  { label: 'Operating income', source: 'income', key: 'operating_income', kind: 'money' },
  { label: 'Net income', source: 'income', key: 'net_income', kind: 'money' },
  { label: 'Pretax income', source: 'income', key: 'pretax_income', kind: 'money' },
  { label: 'Tax rate', source: 'income', key: 'tax_rate', kind: 'pct' },
  { label: 'Operating margin', source: 'income', key: 'operating_margin', kind: 'pct' },
  { label: 'Net margin', source: 'income', key: 'net_margin', kind: 'pct' },
  { label: 'Long-term debt', source: 'balance', key: 'total_debt', kind: 'money' },
  { label: "Shareholders' equity", source: 'balance', key: 'equity', kind: 'money' },
  { label: 'Return on equity', source: 'ratios', key: 'roe', kind: 'pct' },
  { label: 'Return on capital', source: 'ratios', key: 'roic', kind: 'pct' },
  { label: 'Payout ratio', source: 'ratios', key: 'payout', kind: 'pct' },
  { label: 'Operating cash flow', source: 'cashflow', key: 'cfo', kind: 'money' },
  { label: 'Capital expenditure', source: 'cashflow', key: 'capex', kind: 'money' },
  { label: 'Free cash flow', source: 'cashflow', key: 'fcf', kind: 'money' },
]

const FINANCIAL_INCOME = [
  { label: 'Net interest income', source: 'financial', key: 'net_interest_income', kind: 'money' },
  { label: 'Noninterest revenue', source: 'financial', key: 'noninterest_revenue', kind: 'money' },
  { label: 'Noninterest expense', source: 'financial', key: 'noninterest_expense', kind: 'money' },
  { label: 'Net income', source: 'income', key: 'net_income', kind: 'money' },
  { label: 'Loans', source: 'financial', key: 'loans', kind: 'money' },
  { label: 'Loan loss provision', source: 'financial', key: 'loan_loss_provision', kind: 'money' },
  { label: 'Total assets', source: 'balance', key: 'total_assets', kind: 'money' },
  { label: "Shareholders' equity", source: 'balance', key: 'equity', kind: 'money' },
  { label: 'Return on equity', source: 'ratios', key: 'roe', kind: 'pct' },
  { label: 'Debt / equity', source: 'ratios', key: 'debt_equity', kind: 'pct' },
  { label: 'Payout ratio', source: 'ratios', key: 'payout', kind: 'pct' },
]

const PER_SHARE = [
  { label: 'Earnings per share', key: 'eps', kind: 'num', proj: 'eps' },
  { label: 'Dividends per share', key: 'dps', kind: 'num', proj: 'dps' },
  { label: 'Book value per share', key: 'bvps', kind: 'num' },
  { label: 'Sales per share', key: 'sales_ps', kind: 'num' },
  { label: 'Cash flow per share', key: 'cfps', kind: 'num' },
]

function formatCell(value, kind, annual = true) {
  if (!annual) return 'n/a'
  if (value === null || value === undefined) return '–'
  if (kind === 'money') return fmtMillions(value)
  if (kind === 'pct') return fmtPct(value)
  if (kind === 'price') return fmtPrice(value)
  return fmtNum(value, 2)
}

function readValue(history, row, index) {
  const container = history[row.source]
  const series = container?.[row.key]
  return Array.isArray(series) ? series[index] : null
}

export default function FinancialGrid({ report }) {
  const { history, meta, valuation } = report
  const years = history.fiscal_years || []
  const annualFlags = history.annual_flags || years.map(() => true)
  const projections = valuation.projection_years || []
  const incomeRows = meta.sector === 'bank' ? FINANCIAL_INCOME : INDUSTRIAL_INCOME
  const currency = meta.reporting_currency || 'USD'

  return (
    <section className="report-grid-wrap">
      <div className="report-grid-head">
        <h2>Ten-year record &amp; projection</h2>
        <span>
          Statement currency: {currency} millions (per-share in {currency}); projections in{' '}
          {currency} per share
        </span>
      </div>

      <table className="report-grid">
        <thead>
          <tr>
            <th rowSpan="2" className="row-label">
              Line item
            </th>
            <th colSpan={years.length} className="group-head">
              Fiscal year
            </th>
            <th colSpan={projections.length} className="group-head group-head-proj">
              Projection (base)
            </th>
          </tr>
          <tr>
            {years.map((year, index) => (
              <th key={year} className={annualFlags[index] === false ? 'is-interim' : ''}>
                {year}
                {annualFlags[index] === false ? <sup>†</sup> : null}
              </th>
            ))}
            {projections.map((row) => (
              <th key={row.year} className="proj-head">
                {row.year}E
              </th>
            ))}
          </tr>
        </thead>
        <tbody>
          <tr className="block-row">
            <td>Per share</td>
            <td colSpan={years.length + projections.length}>({currency} per share)</td>
          </tr>
          {PER_SHARE.map((row) => (
            <tr key={row.key}>
              <td className="row-label">{row.label}</td>
              {years.map((year, index) => (
                <td key={year}>{formatCell(history.per_share?.[row.key]?.[index], row.kind, annualFlags[index])}</td>
              ))}
              {projections.map((proj) => (
                <td key={`${row.key}-${proj.year}`} className="proj-cell">
                  {formatCell(proj[row.proj], row.kind)}
                </td>
              ))}
            </tr>
          ))}

          <tr className="block-row">
            <td>{meta.sector === 'bank' ? 'Financial statement' : 'Income & cash flow'}</td>
            <td colSpan={years.length + projections.length}>({currency} millions unless noted)</td>
          </tr>
          {incomeRows.map((row) => (
            <tr key={`${row.source}-${row.key}`}>
              <td className="row-label">{row.label}</td>
              {years.map((year, index) => (
                <td key={year}>{formatCell(readValue(history, row, index), row.kind, annualFlags[index])}</td>
              ))}
              {projections.map((proj) => (
                <td key={`${row.key}-${proj.year}`} className="proj-cell" />
              ))}
            </tr>
          ))}

          <tr className="block-row">
            <td>Valuation</td>
            <td colSpan={years.length + projections.length}>({meta.trading_currency} per share)</td>
          </tr>
          <tr>
            <td className="row-label">Price (model)</td>
            {years.map((year) => (
              <td key={year} className="muted">
                –
              </td>
            ))}
            {projections.map((proj) => (
              <td key={`price-${proj.year}`} className="proj-cell">
                {formatCell(proj.price, 'price')}
              </td>
            ))}
          </tr>
          <tr>
            <td className="row-label">P/E (model)</td>
            {years.map((year) => (
              <td key={year} className="muted">
                –
              </td>
            ))}
            {projections.map((proj) => (
              <td key={`pe-${proj.year}`} className="proj-cell">
                {formatCell(proj.pe, 'num')}
              </td>
            ))}
          </tr>
        </tbody>
      </table>

      <p className="report-grid-foot">
        † Interim-only period: shown as n/a and not interpolated. Projection columns use the base-case EPS
        growth rate and a model P/E; they are not company guidance.
      </p>
    </section>
  )
}
