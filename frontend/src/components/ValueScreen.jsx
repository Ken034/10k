import { useEffect, useState } from 'react'
import { Link } from 'react-router-dom'
import { fetchPeValueScreen } from '../services/api'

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

export default function ValueScreen() {
  const [screen, setScreen] = useState(null)
  const [failed, setFailed] = useState(false)

  useEffect(() => {
    let cancelled = false
    fetchPeValueScreen()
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

  return (
    <section className="mt-14 w-full max-w-4xl">
      <div className="mb-6 text-center">
        <div className="mb-3 font-display text-xs font-semibold uppercase tracking-[0.3em] text-navy">
          Weekly screen
        </div>
        <h2 className="mb-3 font-display text-2xl font-bold text-ink md:text-3xl">
          Cheap, profitable and barely levered
        </h2>
        <p className="mx-auto max-w-2xl text-sm text-muted md:text-base">
          We sweep US, Hong Kong and China listings for companies under 3× earnings, with positive net
          income and debt at or below half of equity. Banks and insurers are left out.
        </p>
      </div>

      {results.length === 0 ? (
        <p className="text-center text-sm text-muted-2">
          No name cleared every threshold this week — the screen stays empty rather than loosening the rules.
        </p>
      ) : (
        <>
          <div className="grid gap-3 sm:grid-cols-2">
            {results.slice(0, 4).map((row) => (
              <Link
                key={`${row.market}:${row.ticker}`}
                to="/value-radar"
                className="flex items-center justify-between gap-3 rounded-xl border border-line-2 bg-paper p-4 transition-colors hover:border-navy/40"
              >
                <div className="min-w-0">
                  <div className="truncate font-semibold text-ink">{row.name}</div>
                  <div className="mt-0.5 font-mono text-xs text-muted-2">
                    {row.ticker} · {MARKET_LABEL[row.market] || row.market} · {row.note}
                  </div>
                </div>
                <div className="shrink-0 text-right">
                  <div className="text-sm font-semibold tabular-nums text-navy">{row.pe?.toFixed(2)}× P/E</div>
                  <div className="mt-0.5 text-xs tabular-nums text-muted-2">
                    {formatPrice(row.price, row.currency)} · {formatMarketCap(row.market_cap, row.currency)}
                  </div>
                </div>
              </Link>
            ))}
          </div>

          <div className="mt-4 text-center">
            <Link to="/value-radar" className="inline-flex min-h-[44px] items-center text-sm font-semibold text-navy">
              See all {results.length} names on Value Radar →
            </Link>
          </div>
        </>
      )}

      <p className="mt-3 text-xs text-faint">
        Screen reads the latest cached quotes and statements. Cheap is not the same as mispriced; each row is
        a starting point, not investment advice.
      </p>
    </section>
  )
}
