import { useCallback, useEffect, useState } from 'react'
import { Link } from 'react-router-dom'
import { Loader2, RefreshCw } from 'lucide-react'
import {
  fetchFeed,
  fetchFeedInterests,
  recordFeedEvent,
  saveFeedInterests,
} from '../services/api'

const TYPE_STYLE = {
  story: 'border-navy/40 bg-navy-tint text-navy',
  article: 'border-gold/60 bg-gold-tint text-gold-ink',
  founder: 'border-line-2 bg-paper-3 text-ink-3',
  screen: 'border-success/40 bg-success-tint text-success',
  filing: 'border-line-2 bg-paper-3 text-muted',
  report: 'border-line-2 bg-paper-2 text-muted',
}

const TYPE_LABEL = {
  story: 'Failure story',
  article: 'Long read',
  founder: 'Founder profile',
  screen: 'Value Radar',
  filing: 'Filing',
  report: 'Report',
}

function metaLine(item) {
  const meta = item.meta || {}
  const parts = []
  if (meta.reading_minutes) parts.push(`${meta.reading_minutes} min read`)
  if (meta.year) parts.push(String(meta.year))
  if (meta.market) parts.push(meta.market)
  if (meta.filed_at) parts.push(meta.filed_at)
  return parts.join(' · ')
}

export default function FeedSection() {
  const [items, setItems] = useState([])
  const [cursor, setCursor] = useState(null)
  const [options, setOptions] = useState([])
  const [selected, setSelected] = useState([])
  const [loading, setLoading] = useState(true)
  const [loadingMore, setLoadingMore] = useState(false)
  const [failed, setFailed] = useState(false)

  const loadFirstPage = useCallback(async () => {
    setLoading(true)
    setFailed(false)
    try {
      const { data } = await fetchFeed({ limit: 8 })
      setItems(data.items || [])
      setCursor(data.next_cursor || null)
      setSelected(data.interests || [])
    } catch {
      setFailed(true)
    } finally {
      setLoading(false)
    }
  }, [])

  useEffect(() => {
    loadFirstPage()
    fetchFeedInterests()
      .then(({ data }) => setOptions(data.options || []))
      .catch(() => setOptions([]))
  }, [loadFirstPage])

  const toggleInterest = async (id) => {
    const next = selected.includes(id) ? selected.filter((item) => item !== id) : [...selected, id]
    setSelected(next)
    try {
      await saveFeedInterests(next)
    } catch {
      setSelected(selected)
      return
    }
    loadFirstPage()
  }

  const loadMore = async () => {
    if (!cursor || loadingMore) return
    setLoadingMore(true)
    try {
      const { data } = await fetchFeed({ limit: 8, cursor })
      setItems((current) => {
        const seen = new Set(current.map((item) => item.id))
        return [...current, ...(data.items || []).filter((item) => !seen.has(item.id))]
      })
      setCursor(data.next_cursor || null)
    } catch {
      setCursor(cursor)
    } finally {
      setLoadingMore(false)
    }
  }

  const handleOpen = (item) => {
    recordFeedEvent(item.id, 'click', item.tags || []).catch(() => {})
  }

  return (
    <section className="mt-14 w-full max-w-4xl" aria-labelledby="feed-heading">
      <div className="mb-5 text-center">
        <div className="mb-2 font-display text-xs font-semibold uppercase tracking-[0.3em] text-navy">
          For you
        </div>
        <h2 id="feed-heading" className="font-display text-2xl font-bold text-ink md:text-3xl">
          A reading feed that learns from what you open
        </h2>
        <p className="mx-auto mt-2 max-w-2xl text-sm text-muted">
          Pick the topics you follow. The mix leans on your clicks and saves, keeps some room for
          surprises, and drops anything you have already read.
        </p>
      </div>

      {options.length > 0 && (
        <div className="mb-5 flex flex-wrap justify-center gap-2" role="group" aria-label="Topics">
          {options.map((option) => {
            const active = selected.includes(option.id)
            return (
              <button
                key={option.id}
                type="button"
                aria-pressed={active}
                title={option.description}
                onClick={() => toggleInterest(option.id)}
                className={`inline-flex min-h-[44px] items-center rounded-full border px-4 text-sm transition-colors ${
                  active
                    ? 'border-navy bg-navy text-paper'
                    : 'border-line-2 bg-paper text-muted hover:border-navy/50 hover:text-navy'
                }`}
              >
                {option.label}
              </button>
            )
          })}
        </div>
      )}

      {failed ? (
        <div className="rounded-xl border border-line-2 bg-paper p-6 text-center text-sm text-muted">
          The feed could not load right now.
          <button
            type="button"
            onClick={loadFirstPage}
            className="ml-2 inline-flex min-h-[44px] items-center gap-1.5 rounded-lg border border-line-2 px-3 text-ink-3 hover:border-navy/50 hover:text-navy"
          >
            <RefreshCw className="h-4 w-4" />
            Try again
          </button>
        </div>
      ) : loading ? (
        <div className="flex min-h-[120px] items-center justify-center text-muted">
          <Loader2 className="mr-2 h-4 w-4 animate-spin" />
          Building your feed…
        </div>
      ) : items.length === 0 ? (
        <p className="rounded-xl border border-line-2 bg-paper p-6 text-center text-sm text-muted">
          Nothing new right now. Clear a topic filter or check back later.
        </p>
      ) : (
        <div className="grid gap-4 md:grid-cols-2">
          {items.map((item) => (
            <Link
              key={item.id}
              to={item.href}
              onClick={() => handleOpen(item)}
              className="group flex flex-col rounded-xl border border-line-2 bg-paper p-5 shadow-sheet transition-colors hover:border-navy/40"
            >
              <div className="flex items-center justify-between gap-2">
                <span
                  className={`rounded-full border px-2 py-0.5 text-[11px] font-semibold uppercase tracking-wide ${
                    TYPE_STYLE[item.type] || 'border-line-2 bg-paper-2 text-muted'
                  }`}
                >
                  {TYPE_LABEL[item.type] || item.type}
                </span>
                {item.meta?.badge && (
                  <span className="text-[11px] text-faint">{item.meta.badge}</span>
                )}
              </div>
              <h3 className="mt-3 font-display text-lg font-bold leading-snug text-ink group-hover:text-navy">
                {item.title}
              </h3>
              {item.summary && (
                <p className="mt-2 line-clamp-3 flex-1 text-sm leading-relaxed text-ink-3">
                  {item.summary}
                </p>
              )}
              <div className="mt-3 flex items-center justify-between gap-2 text-xs text-muted-2">
                <span>{metaLine(item)}</span>
                <span className="font-semibold text-navy">Open →</span>
              </div>
            </Link>
          ))}
        </div>
      )}

      {cursor && !loading && !failed && (
        <div className="mt-5 text-center">
          <button
            type="button"
            onClick={loadMore}
            disabled={loadingMore}
            className="inline-flex min-h-[44px] items-center gap-2 rounded-xl border border-line-2 bg-paper px-5 text-sm font-semibold text-ink-3 transition-colors hover:border-navy/50 hover:text-navy disabled:opacity-60"
          >
            {loadingMore && <Loader2 className="h-4 w-4 animate-spin" />}
            {loadingMore ? 'Loading…' : 'Load more'}
          </button>
        </div>
      )}
    </section>
  )
}
