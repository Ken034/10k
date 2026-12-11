import { useEffect, useState } from 'react'
import { Link } from 'react-router-dom'
import { ExternalLink, Loader2 } from 'lucide-react'
import PageShell from '../components/PageShell'
import { fetchPeValueScreen, fetchWeeklyDigest } from '../services/api'

const MARKET_LABEL = { US: 'US', HK: 'Hong Kong', CN: 'China' }
const SYMBOL = { USD: '$', HKD: 'HK$', CNY: 'RMB ' }
const DIGEST_URL = `${import.meta.env.VITE_API_BASE || ''}/api/screener/pe-value/weekly?format=html`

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
  return Number.isNaN(date.getTime())
    ? ''
    : date.toLocaleDateString(undefined, { day: 'numeric', month: 'short', year: 'numeric' })
}

function CriteriaChip({ children }) {
  return (
    <span className="rounded-full border border-line-2 bg-paper px-3 py-1 text-xs text-ink-3">
      {children}
    </span>
  )
}

export default function ValueRadarPage() {
  const [screen, setScreen] = useState(null)
  const [digest, setDigest] = useState(null)
  const [loading, setLoading] = useState(true)
  const [failed, setFailed] = useState(false)

  useEffect(() => {
    let cancelled = false
    Promise.all([fetchPeValueScreen(), fetchWeeklyDigest().catch(() => null)])
      .then(([value, weekly]) => {
        if (cancelled) return
        setScreen(value.data)
        setDigest(weekly?.data || null)
      })
      .catch(() => !cancelled && setFailed(true))
      .finally(() => !cancelled && setLoading(false))
    return () => {
      cancelled = true
    }
  }, [])

  if (loading) {
    return (
      <PageShell eyebrow="Weekly screen" title="Value Radar">
        <div className="flex items-center text-sm text-muted">
          <Loader2 className="mr-2 h-4 w-4 animate-spin" />
          Running the screen…
        </div>
      </PageShell>
    )
  }

  if (failed || !screen) {
    return (
      <PageShell eyebrow="Weekly screen" title="Value Radar">
        <p className="rounded-xl border border-line-2 bg-paper p-6 text-sm text-muted">
          The screen could not load right now. Try again in a moment.
        </p>
      </PageShell>
    )
  }

  const results = screen.results || []
  const criteria = screen.criteria || {}
  const asOf = formatDate(screen.screened_at)

  return (
    <PageShell
      eyebrow="Weekly screen"
      title="Value Radar"
      description="A deliberately narrow sweep of the cached US, Hong Kong and China universe: profitable companies trading under 3× earnings with debts that do not swamp the equity."
    >
      <div className="mb-6 flex flex-wrap items-center gap-2">
        <CriteriaChip>0 &lt; P/E &lt; {criteria.pe_max_exclusive ?? 3}</CriteriaChip>
        <CriteriaChip>Positive net income</CriteriaChip>
        <CriteriaChip>D/E ≤ {criteria.max_debt_to_equity ?? 0.5}</CriteriaChip>
        <CriteriaChip>Banks &amp; insurers excluded</CriteriaChip>
        <CriteriaChip>Price &gt; 0</CriteriaChip>
      </div>

      <div className="mb-6 grid grid-cols-2 gap-3 sm:grid-cols-3">
        <div className="rounded-xl border border-line-2 bg-paper p-4">
          <div className="text-xs uppercase tracking-wide text-faint">Names passing</div>
          <div className="mt-1 font-display text-2xl font-bold text-ink">{results.length}</div>
        </div>
        <div className="rounded-xl border border-line-2 bg-paper p-4">
          <div className="text-xs uppercase tracking-wide text-faint">Universe screened</div>
          <div className="mt-1 font-display text-2xl font-bold text-ink">{screen.universe_size ?? 0}</div>
        </div>
        <div className="col-span-2 rounded-xl border border-line-2 bg-paper p-4 sm:col-span-1">
          <div className="text-xs uppercase tracking-wide text-faint">Screened</div>
          <div className="mt-1 text-sm font-semibold text-ink-2">{asOf || '—'}</div>
        </div>
      </div>

      {results.length === 0 ? (
        <p className="rounded-xl border border-line-2 bg-paper p-6 text-sm leading-relaxed text-muted">
          No name passed the screen this week. The screen reads the latest cached quotes and statements;
          when none clear every threshold it stays empty rather than loosening the rules.
        </p>
      ) : (
        <>
          <div className="hidden overflow-x-auto rounded-xl border border-line-2 bg-paper sm:block">
            <table className="w-full min-w-[720px] border-collapse text-sm">
              <thead>
                <tr className="bg-paper-2">
                  <th className="border-b border-line-2 px-4 py-3 text-left font-semibold text-ink-3">Company</th>
                  <th className="border-b border-line-2 px-3 py-3 text-left font-semibold text-muted">Market</th>
                  <th className="border-b border-line-2 px-3 py-3 text-right font-semibold text-muted">Price</th>
                  <th className="border-b border-line-2 px-3 py-3 text-right font-semibold text-muted">P/E</th>
                  <th className="border-b border-line-2 px-3 py-3 text-right font-semibold text-muted">D/E</th>
                  <th className="border-b border-line-2 px-3 py-3 text-right font-semibold text-muted">Market cap</th>
                  <th className="border-b border-line-2 px-4 py-3 text-left font-semibold text-muted">Leverage note</th>
                </tr>
              </thead>
              <tbody>
                {results.map((row, index) => (
                  <tr key={`${row.market}:${row.ticker}`} className={index % 2 === 0 ? 'bg-paper' : 'bg-paper-2'}>
                    <td className="border-b border-line px-4 py-3">
                      <Link to={`/company/${encodeURIComponent(row.ticker)}`} className="text-ink-2 hover:text-navy-2">
                        {row.name}
                      </Link>
                      <span className="ml-2 font-mono text-xs text-muted-2">{row.ticker}</span>
                    </td>
                    <td className="whitespace-nowrap border-b border-line px-3 py-3 text-muted">
                      {MARKET_LABEL[row.market] || row.market}
                    </td>
                    <td className="whitespace-nowrap border-b border-line px-3 py-3 text-right tabular-nums">
                      {formatPrice(row.price, row.currency)}
                    </td>
                    <td className="whitespace-nowrap border-b border-line px-3 py-3 text-right tabular-nums">
                      {row.pe?.toFixed(2)}
                    </td>
                    <td className="whitespace-nowrap border-b border-line px-3 py-3 text-right tabular-nums">
                      {row.debt_to_equity?.toFixed(2)}
                    </td>
                    <td className="whitespace-nowrap border-b border-line px-3 py-3 text-right tabular-nums">
                      {formatMarketCap(row.market_cap, row.currency)}
                    </td>
                    <td className="border-b border-line px-4 py-3 text-xs text-muted-2">{row.note}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>

          <div className="space-y-3 sm:hidden">
            {results.map((row) => (
              <article
                key={`${row.market}:${row.ticker}`}
                className="rounded-xl border border-line-2 bg-paper p-4 shadow-sheet"
              >
                <div className="flex items-start justify-between gap-3">
                  <div>
                    <Link
                      to={`/company/${encodeURIComponent(row.ticker)}`}
                      className="font-semibold text-ink hover:text-navy"
                    >
                      {row.name}
                    </Link>
                    <div className="mt-0.5 font-mono text-xs text-muted-2">
                      {row.ticker} · {MARKET_LABEL[row.market] || row.market}
                    </div>
                  </div>
                  <span className="rounded-full border border-success/40 bg-success-tint px-2 py-0.5 text-xs font-semibold text-success">
                    P/E {row.pe?.toFixed(2)}
                  </span>
                </div>
                <dl className="mt-3 grid grid-cols-3 gap-2 text-xs">
                  <div>
                    <dt className="text-faint">Price</dt>
                    <dd className="mt-0.5 font-semibold tabular-nums text-ink-2">
                      {formatPrice(row.price, row.currency)}
                    </dd>
                  </div>
                  <div>
                    <dt className="text-faint">D/E</dt>
                    <dd className="mt-0.5 font-semibold tabular-nums text-ink-2">{row.debt_to_equity?.toFixed(2)}</dd>
                  </div>
                  <div>
                    <dt className="text-faint">Market cap</dt>
                    <dd className="mt-0.5 font-semibold tabular-nums text-ink-2">
                      {formatMarketCap(row.market_cap, row.currency)}
                    </dd>
                  </div>
                </dl>
                <p className="mt-2 text-xs text-muted-2">{row.note}</p>
              </article>
            ))}
          </div>
        </>
      )}

      <section className="mt-8 rounded-xl border border-line-2 bg-paper p-5">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <div>
            <h2 className="font-display text-sm font-bold uppercase tracking-[0.2em] text-navy">Weekly digest</h2>
            <p className="mt-1 text-sm text-muted">
              {digest
                ? `Week ${digest.week} · ${digest.item_count} pick${digest.item_count === 1 ? '' : 's'}. One snapshot per ISO week; the digest is idempotent.`
                : 'The weekly digest is generated by a scheduled job.'}
            </p>
          </div>
          <a
            href={DIGEST_URL}
            target="_blank"
            rel="noopener noreferrer"
            className="inline-flex min-h-[44px] items-center gap-2 rounded-xl border border-line-2 px-4 text-sm font-semibold text-ink-3 hover:border-navy/50 hover:text-navy"
          >
            <ExternalLink className="h-4 w-4" />
            Open HTML digest
          </a>
        </div>
      </section>

      {screen.excluded && (
        <p className="mt-4 text-xs text-muted-2">
          Excluded this run: {screen.excluded.financials ?? 0} banks/insurers and{' '}
          {screen.excluded.leverage_unknown ?? 0} names without usable debt data.
        </p>
      )}

      {screen.caveat && (
        <p className="mt-4 rounded-xl border border-gold/60 bg-gold-tint p-4 text-sm leading-relaxed text-ink-3">
          {screen.caveat}
        </p>
      )}

      <p className="mt-3 text-xs leading-relaxed text-faint">{screen.disclaimer}</p>
    </PageShell>
  )
}
