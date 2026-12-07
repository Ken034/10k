import { useEffect, useState } from 'react'
import { Link } from 'react-router-dom'
import { fetchValueScreen } from '../services/api'

const MARKET_LABEL = { US: 'US', HK: 'Hong Kong', CN: 'China' }
const SYMBOL = { USD: '$', HKD: 'HK$', CNY: 'RMB ' }

const formatPrice = (value, currency) =>
  value === null || value === undefined ? '-' : `${SYMBOL[currency] || ''}${value.toFixed(2)}`

const formatMarketCap = (value, currency) => {
  if (!value) return '-'
  const symbol = SYMBOL[currency] || ''
  if (value >= 1e12) return `${symbol}${(value / 1e12).toFixed(2)}T`
  if (value >= 1e9) return `${symbol}${(value / 1e9).toFixed(2)}B`
  if (value >= 1e6) return `${symbol}${(value / 1e6).toFixed(0)}M`
  return `${symbol}${value.toLocaleString()}`
}

const formatDate = (iso) => {
  if (!iso) return ''
  const date = new Date(iso)
  return Number.isNaN(date.getTime()) ? '' : date.toLocaleDateString(undefined, { day: 'numeric', month: 'short', year: 'numeric' })
}

export default function ValueScreen() {
  const [screen, setScreen] = useState(null)
  const [failed, setFailed] = useState(false)

  useEffect(() => {
    let cancelled = false
    fetchValueScreen()
      .then(({ data }) => {
        if (!cancelled) setScreen(data)
      })
      .catch(() => {
        if (!cancelled) setFailed(true)
      })
    return () => {
      cancelled = true
    }
  }, [])

  if (failed || !screen) return null

  const results = screen.results || []
  const band = (screen.markets || []).reduce((total, market) => total + (market.band || 0), 0)
  const asOf = formatDate(screen.as_of)

  return (
    <section className="w-full max-w-4xl mt-14">
      <div className="text-center mb-6">
        <div className="font-display text-xs font-semibold uppercase tracking-[0.3em] text-navy mb-3">
          Weekly screen
        </div>
        <h2 className="text-2xl md:text-3xl font-bold font-display text-ink mb-3">
          Cheap and nearly debt-free
        </h2>
        <p className="text-sm md:text-base text-muted max-w-2xl mx-auto">
          Every week we sweep the NYSE, Nasdaq, Hong Kong, Shanghai and Shenzhen listings for companies
          trading under 3× earnings whose total debt is 10% or less of their assets.
        </p>
      </div>

      {results.length === 0 ? (
        <p className="text-center text-sm text-muted-2">
          The next screen runs this week — check back shortly.
        </p>
      ) : (
        <>
          <p className="text-center text-xs text-muted-2 mb-4">
            {asOf ? `Screened ${asOf} · ` : ''}
            {band.toLocaleString()} listings under 3× earnings · {results.length} with almost no debt
          </p>

          <div className="rounded-xl border border-line-2 overflow-x-auto bg-paper">
            <table className="w-full min-w-[640px] border-collapse text-sm">
              <thead>
                <tr className="bg-paper-2">
                  <th className="text-left font-semibold text-ink-3 px-4 py-3 border-b border-line-2">Company</th>
                  <th className="text-left font-semibold text-muted px-3 py-3 border-b border-line-2">Market</th>
                  <th className="text-right font-semibold text-muted px-3 py-3 border-b border-line-2">Price</th>
                  <th className="text-right font-semibold text-muted px-3 py-3 border-b border-line-2">P/E</th>
                  <th className="text-right font-semibold text-muted px-3 py-3 border-b border-line-2">Debt / assets</th>
                  <th className="text-right font-semibold text-muted px-4 py-3 border-b border-line-2">Market cap</th>
                </tr>
              </thead>
              <tbody>
                {results.map((row, index) => (
                  <tr key={row.ticker} className={index % 2 === 0 ? 'bg-paper' : 'bg-paper-2'}>
                    <td className="px-4 py-3 border-b border-line">
                      <Link to={`/company/${row.ticker}`} className="text-ink-2 hover:text-navy-2 transition-colors">
                        {row.name}
                      </Link>
                      <span className="ml-2 text-xs text-muted-2 font-mono">{row.ticker}</span>
                    </td>
                    <td className="px-3 py-3 border-b border-line text-muted whitespace-nowrap">
                      {MARKET_LABEL[row.market] || row.market}
                    </td>
                    <td className="px-3 py-3 border-b border-line text-right tabular-nums whitespace-nowrap">
                      {formatPrice(row.price, row.currency)}
                    </td>
                    <td className="px-3 py-3 border-b border-line text-right tabular-nums whitespace-nowrap">
                      {row.pe?.toFixed(2)}
                    </td>
                    <td className="px-3 py-3 border-b border-line text-right tabular-nums whitespace-nowrap">
                      {(row.debt_to_assets * 100).toFixed(2)}%
                    </td>
                    <td className="px-4 py-3 border-b border-line text-right tabular-nums whitespace-nowrap">
                      {formatMarketCap(row.market_cap, row.currency)}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>

          <p className="sm:hidden mt-2 text-xs text-muted-2">
            Swipe sideways for price, P/E, debt and market cap.
          </p>

          <p className="mt-3 text-xs text-faint">
            Prices and earnings from Yahoo Finance and Sina; debt and assets from the latest reported balance
            sheet. Banks, insurers and funds are left out, and small listings are skipped (under US$50M, HK$200M
            or RMB 200M of market value). Informational purposes only — not investment advice.
          </p>
        </>
      )}
    </section>
  )
}
