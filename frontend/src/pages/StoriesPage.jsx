import { useEffect, useState } from 'react'
import { Link } from 'react-router-dom'
import { FileText } from 'lucide-react'
import PageShell from '../components/PageShell'
import { fetchStories, fetchTodayStory } from '../services/api'

const CATEGORY_LABEL = {
  fraud: 'Fraud',
  disruption: 'Disruption',
  leverage: 'Leverage',
  retail: 'Retail',
  founder: 'Founder',
}

export default function StoriesPage() {
  const [stories, setStories] = useState([])
  const [today, setToday] = useState(null)
  const [loading, setLoading] = useState(true)
  const [failed, setFailed] = useState(false)

  useEffect(() => {
    let cancelled = false
    Promise.all([fetchStories(), fetchTodayStory()])
      .then(([list, daily]) => {
        if (cancelled) return
        setStories(list.data.stories || [])
        setToday(daily.data.story || null)
      })
      .catch(() => !cancelled && setFailed(true))
      .finally(() => !cancelled && setLoading(false))
    return () => {
      cancelled = true
    }
  }, [])

  return (
    <PageShell
      eyebrow="Failure library"
      title="Business failure stories"
      description="A rotating set of short, sourced post-mortems: what the cash engine was, how it weakened, and what the company tried in response."
    >
      {loading ? (
        <p className="text-sm text-muted">Loading stories…</p>
      ) : failed ? (
        <p className="rounded-xl border border-line-2 bg-paper p-6 text-sm text-muted">
          Stories could not load right now.
        </p>
      ) : (
        <>
          {today && (
            <Link
              to={`/stories/${today.slug}`}
              className="mb-8 block rounded-2xl border border-navy/30 bg-navy-tint p-6 shadow-sheet transition-colors hover:border-navy"
            >
              <div className="flex flex-wrap items-center gap-2 text-[11px] font-semibold uppercase tracking-wide text-navy">
                <span className="rounded-full bg-navy px-2.5 py-1 text-paper">Today</span>
                <span>{CATEGORY_LABEL[today.category] || today.category}</span>
                <span>·</span>
                <span>{today.year}</span>
                <span>·</span>
                <span>{today.market}</span>
              </div>
              <h2 className="mt-3 font-display text-xl font-bold text-ink">The {today.subject} failure</h2>
              <p className="mt-2 text-sm leading-relaxed text-ink-3">{today.summary}</p>
              <p className="mt-3 text-sm font-semibold text-navy">Read today's case →</p>
            </Link>
          )}

          <div className="grid gap-4 md:grid-cols-2">
            {stories.map((story) => (
              <article
                key={story.slug}
                className="flex flex-col rounded-xl border border-line-2 bg-paper p-5 shadow-sheet"
              >
                <div className="flex flex-wrap items-center justify-between gap-2 text-[11px] text-muted-2">
                  <span className="font-semibold uppercase tracking-wide text-navy">
                    {CATEGORY_LABEL[story.category] || story.category}
                  </span>
                  <span>{story.year} · {story.market}</span>
                </div>
                <Link to={`/stories/${story.slug}`} className="mt-2 font-display text-lg font-bold text-ink hover:text-navy">
                  {story.subject}
                </Link>
                <p className="mt-2 flex-1 text-sm leading-relaxed text-ink-3">{story.summary}</p>
                <div className="mt-4 flex flex-wrap items-center gap-3">
                  <Link
                    to={`/stories/${story.slug}`}
                    className="inline-flex min-h-[44px] items-center text-sm font-semibold text-navy"
                  >
                    Read case →
                  </Link>
                  {story.pdf && (
                    <a
                      href={story.pdf}
                      target="_blank"
                      rel="noopener noreferrer"
                      className="inline-flex min-h-[44px] items-center gap-1.5 text-xs text-muted hover:text-navy"
                    >
                      <FileText className="h-3.5 w-3.5" />
                      PDF
                    </a>
                  )}
                </div>
              </article>
            ))}
          </div>
        </>
      )}
    </PageShell>
  )
}
