import { useEffect, useState } from 'react'
import { Link, useParams } from 'react-router-dom'
import { ArrowLeft, ExternalLink, FileText } from 'lucide-react'
import PageShell from '../components/PageShell'
import { fetchArticles, fetchStory } from '../services/api'

const CATEGORY_LABEL = {
  fraud: 'Fraud',
  disruption: 'Disruption',
  leverage: 'Leverage',
  retail: 'Retail',
  founder: 'Founder',
}

export default function StoryDetailPage() {
  const { slug } = useParams()
  const [story, setStory] = useState(null)
  const [related, setRelated] = useState(null)
  const [loading, setLoading] = useState(true)
  const [failed, setFailed] = useState(false)

  useEffect(() => {
    let cancelled = false
    setLoading(true)
    setFailed(false)
    Promise.all([fetchStory(slug), fetchArticles().catch(() => null)])
      .then(([detail, articles]) => {
        if (cancelled) return
        setStory(detail.data)
        const match = (articles?.data?.articles || []).find((item) => item.related_story === slug)
        setRelated(match || null)
      })
      .catch(() => !cancelled && setFailed(true))
      .finally(() => !cancelled && setLoading(false))
    return () => {
      cancelled = true
    }
  }, [slug])

  if (loading) {
    return (
      <PageShell eyebrow="Failure library" title="Loading case study…" backTo="/stories" backLabel="Back to stories">
        <p className="text-sm text-muted">Fetching the case…</p>
      </PageShell>
    )
  }

  if (failed || !story) {
    return (
      <PageShell eyebrow="Failure library" title="Case study not found" backTo="/stories" backLabel="Back to stories">
        <p className="rounded-xl border border-line-2 bg-paper p-6 text-sm text-muted">
          This case study is not available. <Link to="/stories" className="font-semibold text-navy">Browse all stories</Link>.
        </p>
      </PageShell>
    )
  }

  return (
    <PageShell
      eyebrow={`${CATEGORY_LABEL[story.category] || story.category} · ${story.year}`}
      title={`The ${story.subject} failure`}
      description={story.summary}
      backTo="/stories"
      backLabel="Back to stories"
    >
      <div className="grid gap-6 md:grid-cols-[minmax(0,1fr)_260px]">
        <div className="space-y-6">
          <section className="rounded-xl border border-line-2 bg-paper p-6 shadow-sheet">
            <h2 className="font-display text-sm font-bold uppercase tracking-[0.2em] text-navy">The lesson</h2>
            <p className="mt-3 text-base leading-relaxed text-ink-2">{story.lesson}</p>
          </section>

          <section className="rounded-xl border border-line-2 bg-paper p-6">
            <h2 className="font-display text-sm font-bold uppercase tracking-[0.2em] text-navy">Context</h2>
            <dl className="mt-4 grid grid-cols-2 gap-4 text-sm">
              <div>
                <dt className="text-xs uppercase tracking-wide text-faint">Market</dt>
                <dd className="mt-1 text-ink-2">{story.market}</dd>
              </div>
              <div>
                <dt className="text-xs uppercase tracking-wide text-faint">Sector</dt>
                <dd className="mt-1 text-ink-2">{story.sector}</dd>
              </div>
              <div>
                <dt className="text-xs uppercase tracking-wide text-faint">Category</dt>
                <dd className="mt-1 text-ink-2">{CATEGORY_LABEL[story.category] || story.category}</dd>
              </div>
              <div>
                <dt className="text-xs uppercase tracking-wide text-faint">Year</dt>
                <dd className="mt-1 text-ink-2">{story.year}</dd>
              </div>
            </dl>
          </section>

          {related && (
            <section className="rounded-xl border border-gold/60 bg-gold-tint p-6">
              <h2 className="font-display text-sm font-bold uppercase tracking-[0.2em] text-gold-ink">
                Long-read version
              </h2>
              <p className="mt-2 text-sm text-ink-3">
                A deeper, sourced case study on the same failure: {related.title}.
              </p>
              <Link
                to={`/articles/${related.slug}`}
                className="mt-3 inline-flex min-h-[44px] items-center text-sm font-semibold text-gold-ink underline"
              >
                Read the {related.reading_minutes}-minute case study →
              </Link>
            </section>
          )}
        </div>

        <aside className="space-y-4">
          <section className="rounded-xl border border-line-2 bg-paper p-5">
            <h2 className="font-display text-sm font-bold uppercase tracking-[0.2em] text-navy">Sources</h2>
            <ul className="mt-3 space-y-2 text-sm">
              {(story.sources || []).map((source) => (
                <li key={source.url}>
                  <a
                    href={source.url}
                    target="_blank"
                    rel="noopener noreferrer"
                    className="inline-flex items-start gap-1.5 text-navy-2 underline decoration-line-2 underline-offset-2 hover:text-navy"
                  >
                    <ExternalLink className="mt-0.5 h-3.5 w-3.5 shrink-0" />
                    {source.label}
                  </a>
                </li>
              ))}
            </ul>
          </section>

          {story.pdf && (
            <a
              href={story.pdf}
              target="_blank"
              rel="noopener noreferrer"
              className="flex min-h-[44px] items-center gap-2 rounded-xl border border-line-2 bg-paper px-4 text-sm font-semibold text-ink-3 hover:border-navy/50 hover:text-navy"
            >
              <FileText className="h-4 w-4" />
              Open the case PDF
            </a>
          )}

          <Link
            to="/stories"
            className="flex min-h-[44px] items-center gap-2 rounded-xl border border-line-2 bg-paper px-4 text-sm text-muted hover:border-navy/50 hover:text-navy"
          >
            <ArrowLeft className="h-4 w-4" />
            All failure stories
          </Link>
        </aside>
      </div>

      <p className="mt-8 text-xs leading-relaxed text-faint">
        Researched summary compiled from the sources listed above. Retrospective analysis, not investment advice.
      </p>
    </PageShell>
  )
}
