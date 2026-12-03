import { useEffect, useRef, useState } from 'react'
import { Link } from 'react-router-dom'
import { ArrowUpRight, RefreshCw, Search } from 'lucide-react'
import { fetchPeers, searchCompanies } from '../../services/api'

const MARKET_LABEL = { US: 'US', HK: 'HK', CN: 'CN' }

function money(value) {
  if (value === null || value === undefined || Number.isNaN(Number(value))) return '—'
  const n = Number(value)
  if (Math.abs(n) >= 1_000_000) return `$${(n / 1_000_000).toFixed(2)}T`
  if (Math.abs(n) >= 1_000) return `$${(n / 1_000).toFixed(1)}B`
  return `$${n.toFixed(0)}M`
}

function pct(value, digits = 1) {
  if (value === null || value === undefined || Number.isNaN(Number(value))) return '—'
  const n = Number(value)
  return `${n > 0 ? '+' : ''}${n.toFixed(digits)}%`
}

function ratio(value) {
  if (value === null || value === undefined || Number.isNaN(Number(value))) return '—'
  return Number(value).toFixed(1)
}

function ratingClass(rating) {
  if (rating === 1) return 'landscape-rating rating-1'
  if (rating === 2) return 'landscape-rating rating-2'
  if (rating === 3) return 'landscape-rating rating-3'
  if (rating === 4) return 'landscape-rating rating-4'
  if (rating === 5) return 'landscape-rating rating-5'
  return 'landscape-rating rating-none'
}

function Scatter({ rows }) {
  const points = rows
    .filter(
      (row) =>
        row.revenue_growth_pct !== null &&
        row.revenue_growth_pct !== undefined &&
        row.net_margin_pct !== null &&
        row.net_margin_pct !== undefined
    )

  if (points.length < 2) {
    return <p className="landscape-chart-empty">Not enough growth and margin data for a chart.</p>
  }

  const width = 560
  const height = 240
  const pad = { top: 18, right: 18, bottom: 34, left: 44 }
  const xs = points.map((row) => Number(row.revenue_growth_pct))
  const ys = points.map((row) => Number(row.net_margin_pct))
  const minX = Math.min(...xs, 0)
  const maxX = Math.max(...xs, 0)
  const minY = Math.min(...ys, 0)
  const maxY = Math.max(...ys, 0)
  const spanX = maxX - minX || 1
  const spanY = maxY - minY || 1
  const scaleX = (value) =>
    pad.left + ((value - minX) / spanX) * (width - pad.left - pad.right)
  const scaleY = (value) =>
    height - pad.bottom - ((value - minY) / spanY) * (height - pad.top - pad.bottom)

  return (
    <svg
      className="landscape-chart"
      viewBox={`0 0 ${width} ${height}`}
      role="img"
      aria-label="Revenue growth versus net margin"
    >
      <line x1={pad.left} y1={scaleY(0)} x2={width - pad.right} y2={scaleY(0)} className="chart-axis" />
      <line x1={scaleX(0)} y1={pad.top} x2={scaleX(0)} y2={height - pad.bottom} className="chart-axis" />
      <text x={width - pad.right} y={height - 8} className="chart-label" textAnchor="end">
        Revenue growth →
      </text>
      <text x={10} y={pad.top + 4} className="chart-label">
        Net margin
      </text>
      {points.map((row) => {
        const cx = scaleX(Number(row.revenue_growth_pct))
        const cy = scaleY(Number(row.net_margin_pct))
        const flip = cx > width - pad.right - 64
        return (
          <g key={row.ticker}>
            <circle
              cx={cx}
              cy={cy}
              r={row.is_subject ? 7 : 5}
              className={row.is_subject ? 'chart-dot chart-dot-subject' : 'chart-dot'}
            >
              <title>
                {row.ticker}: growth {pct(row.revenue_growth_pct)}, margin {pct(row.net_margin_pct)}
              </title>
            </circle>
            <text
              x={flip ? cx - 8 : cx + 8}
              y={cy + 3}
              textAnchor={flip ? 'end' : 'start'}
              className={row.is_subject ? 'chart-tick chart-tick-subject' : 'chart-tick'}
            >
              {row.ticker}
            </text>
          </g>
        )
      })}
    </svg>
  )
}

export default function CompetitiveLandscape({ ticker }) {
  const [data, setData] = useState(null)
  const [rows, setRows] = useState([])
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState(null)
  const [query, setQuery] = useState('')
  const [suggestions, setSuggestions] = useState([])
  const [swapIndex, setSwapIndex] = useState(null)
  const [swapBusy, setSwapBusy] = useState(false)
  const [swapError, setSwapError] = useState(null)
  const searchRef = useRef(null)

  useEffect(() => {
    let active = true
    setLoading(true)
    setError(null)
    setData(null)
    setRows([])
    setSwapIndex(null)
    setQuery('')
    setSuggestions([])
    fetchPeers(ticker)
      .then((res) => {
        if (!active) return
        setData(res.data)
        setRows([res.data.subject, ...(res.data.peers || [])])
      })
      .catch((err) => {
        if (active) setError(err.response?.data?.detail || 'Peer comparison is unavailable')
      })
      .finally(() => {
        if (active) setLoading(false)
      })
    return () => {
      active = false
    }
  }, [ticker])

  useEffect(() => {
    const term = query.trim()
    if (term.length < 2) {
      setSuggestions([])
      return undefined
    }
    let active = true
    const timer = setTimeout(() => {
      searchCompanies(term)
        .then((res) => {
          if (active) setSuggestions((res.data?.results || []).slice(0, 6))
        })
        .catch(() => {
          if (active) setSuggestions([])
        })
    }, 260)
    return () => {
      active = false
      clearTimeout(timer)
    }
  }, [query])

  const chartRows = rows
  const selection = data?.selection

  const pickReplacement = async (candidate) => {
    const nextTicker = (candidate.ticker || '').toUpperCase()
    if (!nextTicker || nextTicker === ticker.toUpperCase()) return
    setSwapBusy(true)
    setSwapError(null)
    try {
      const res = await fetchPeers(ticker, { extra: nextTicker })
      const incoming =
        (res.data?.peers || []).find((row) => row.ticker === nextTicker) ||
        [res.data?.subject, ...(res.data?.peers || [])].find((row) => row?.ticker === nextTicker)
      if (!incoming) {
        setSwapError(`No usable statements for ${nextTicker}.`)
        return
      }
      setRows((current) => {
        const existingIndex = current.findIndex((row) => row.ticker === nextTicker)
        if (existingIndex >= 0) {
          if (swapIndex !== null && current[swapIndex] && existingIndex !== swapIndex) {
            const copy = [...current]
            const tmp = copy[swapIndex]
            copy[swapIndex] = copy[existingIndex]
            copy[existingIndex] = tmp
            return copy
          }
          return current
        }
        if (swapIndex !== null && current[swapIndex] && !current[swapIndex].is_subject) {
          const copy = [...current]
          copy[swapIndex] = incoming
          return copy
        }
        return [...current, incoming]
      })
      setQuery('')
      setSuggestions([])
      setSwapIndex(null)
    } catch (err) {
      setSwapError(err.response?.data?.detail || 'Could not load that company.')
    } finally {
      setSwapBusy(false)
    }
  }

  if (loading) {
    return (
      <section className="landscape-section report-no-print">
        <div className="landscape-head">
          <h2>Competitive landscape</h2>
        </div>
        <div className="landscape-loading">
          <RefreshCw className="landscape-spin" size={16} />
          Building the peer set from annual statements…
        </div>
      </section>
    )
  }

  if (error || !data) {
    return (
      <section className="landscape-section report-no-print">
        <div className="landscape-head">
          <h2>Competitive landscape</h2>
        </div>
        <p className="landscape-muted">{error || 'Peer comparison is unavailable for this company.'}</p>
      </section>
    )
  }

  return (
    <section className="landscape-section report-no-print">
      <div className="landscape-head">
        <div>
          <h2>Competitive landscape</h2>
          <p className="landscape-sub">
            {selection?.industry_label || 'Same industry'}
            {selection?.sic && !(selection?.industry_label || '').includes(selection.sic)
              ? ` · SEC SIC ${selection.sic}`
              : ''}{' '}
            · ranked by revenue proximity
          </p>
        </div>
        <div className="landscape-actions">
          {swapIndex !== null ? (
            <span className="landscape-swap-target">
              Replace {rows[swapIndex]?.ticker}
              <button type="button" onClick={() => setSwapIndex(null)}>
                cancel
              </button>
            </span>
          ) : (
            <span className="landscape-muted">Swap a peer:</span>
          )}
          <div className="landscape-search">
            <Search size={14} />
            <input
              ref={searchRef}
              value={query}
              onChange={(event) => setQuery(event.target.value)}
              placeholder="Ticker or name"
              aria-label="Search for a peer to compare"
            />
          </div>
        </div>
      </div>

      {suggestions.length > 0 ? (
        <ul className="landscape-suggestions">
          {suggestions.map((item) => (
            <li key={`${item.ticker}-${item.name}`}>
              <button type="button" onClick={() => pickReplacement(item)} disabled={swapBusy}>
                <strong>{item.ticker}</strong>
                <span>{item.name}</span>
              </button>
            </li>
          ))}
        </ul>
      ) : null}
      {swapBusy ? <p className="landscape-muted">Loading statements…</p> : null}
      {swapError ? <p className="landscape-error">{swapError}</p> : null}

      <div className="landscape-table-wrap">
        <table className="landscape-table">
          <thead>
            <tr>
              <th>Company</th>
              <th>Mkt</th>
              <th className="num">Mkt cap</th>
              <th className="num">Revenue (FY)</th>
              <th className="num">Rev growth</th>
              <th className="num">Net margin</th>
              <th className="num">ROE</th>
              <th className="num">P/E</th>
              <th>Rating</th>
              <th aria-label="Report" />
            </tr>
          </thead>
          <tbody>
            {rows.map((row, index) => (
              <tr key={`${row.ticker}-${index}`} className={row.is_subject ? 'landscape-subject' : ''}>
                <td>
                  <div
                    className="landscape-company"
                    title={
                      row.selection_reason === 'revenue proximity'
                        ? 'Same industry, nearest annual revenue'
                        : row.selection_reason
                    }
                  >
                    <Link to={row.report_url}>{row.ticker}</Link>
                    <span>{row.name}</span>
                    {row.selection_reason === 'user-added' ? (
                      <em className="landscape-badge">session</em>
                    ) : null}
                    {!row.is_subject && !row.same_industry && !row.cross_market && row.selection_reason !== 'user-added' ? (
                      <em className="landscape-badge">adjacent</em>
                    ) : null}
                  </div>
                </td>
                <td>
                  {MARKET_LABEL[row.market] || row.market}
                  {row.cross_market ? <em className="landscape-badge">cross</em> : null}
                </td>
                <td className="num">{money(row.market_cap)}</td>
                <td className="num">
                  {money(row.revenue)}
                  {row.revenue_fy ? <small> FY{row.revenue_fy}</small> : null}
                  {row.revenue_basis === 'net_interest_income' ? <small> NII</small> : null}
                </td>
                <td className="num">{pct(row.revenue_growth_pct)}</td>
                <td className="num">{pct(row.net_margin_pct)}</td>
                <td className="num">{pct(row.roe_pct)}</td>
                <td className="num">{ratio(row.pe)}</td>
                <td>
                  <span className={ratingClass(row.rating)}>{row.rating ?? '—'}</span>
                </td>
                <td className="landscape-row-actions">
                  {row.is_subject ? (
                    <span className="landscape-muted">this report</span>
                  ) : (
                    <>
                      <button
                        type="button"
                        className="landscape-swap"
                        onClick={() => {
                          setSwapIndex(index)
                          setSwapError(null)
                          searchRef.current?.focus()
                        }}
                      >
                        swap
                      </button>
                      <Link to={row.report_url} aria-label={`Open ${row.ticker} report`}>
                        <ArrowUpRight size={14} />
                      </Link>
                    </>
                  )}
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>

      <div className="landscape-chart-wrap">
        <div className="landscape-chart-head">
          <h3>Growth vs margin</h3>
          <span>FY figures · bubble label = ticker</span>
        </div>
        <Scatter rows={chartRows} />
      </div>

      <p className="landscape-foot">
        Market cap and revenue are converted to USD at the quote-date cross rate; missing values stay
        blank. Rating 1–5 is COMLB&apos;s own scale, not Value Line&apos;s Timeliness or Safety.
        {selection?.notes?.length ? ` ${selection.notes.join(' ')}` : ''}
      </p>
    </section>
  )
}
