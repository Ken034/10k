import { useEffect, useState } from 'react'
import { Link, useParams } from 'react-router-dom'
import { ExternalLink, FileText } from 'lucide-react'
import PageShell from '../components/PageShell'
import { fetchArticle } from '../services/api'

const CATEGORY_LABEL = {
  fraud: 'Fraud',
  disruption: 'Disruption',
  leverage: 'Leverage',
  retail: 'Retail',
  founder: 'Founder',
}

export default function ArticlePage() {
  const { slug } = useParams()
  const [article, setArticle] = useState(null)
  const [loading, setLoading] = useState(true)
  const [failed, setFailed] = useState(false)

  useEffect(() => {
    let cancelled = false
    setLoading(true)
    setFailed(false)
    fetchArticle(slug)
      .then(({ data }) => !cancelled && setArticle(data))
      .catch(() => !cancelled && setFailed(true))
      .finally(() => !cancelled && setLoading(false))
    return () => {
      cancelled = true
    }
  }, [slug])

  if (loading) {
    return (
      <PageShell eyebrow="Long read" title="Loading case study…" backTo="/stories" backLabel="Back to stories">
        <p className="text-sm text-muted">Fetching the case…</p>
      </PageShell>
    )
  }

  if (failed || !article) {
    return (
      <PageShell eyebrow="Long read" title="Case study not found" backTo="/stories" backLabel="Back to stories">
        <p className="rounded-xl border border-line-2 bg-paper p-6 text-sm text-muted">
          This long read is not available. <Link to="/stories" className="font-semibold text-navy">Browse the failure library</Link>.
        </p>
      </PageShell>
    )
  }

  return (
    <PageShell
      eyebrow={`${CATEGORY_LABEL[article.category] || article.category} · ${article.year}`}
      title={article.title}
      description={article.dek}
      backTo={article.related_story ? `/stories/${article.related_story}` : '/stories'}
      backLabel={article.related_story ? 'Back to the story' : 'Back to stories'}
    >
      <div className="grid gap-6 md:grid-cols-[minmax(0,1fr)_260px]">
        <article className="min-w-0">
          <div className="mb-6 flex flex-wrap items-center gap-3 text-xs text-muted-2">
            <span className="rounded-full border border-gold/60 bg-gold-tint px-2.5 py-1 font-semibold uppercase tracking-wide text-gold-ink">
              Long read
            </span>
            <span>{article.reading_minutes} min read</span>
            <span>{article.word_count?.toLocaleString()} words</span>
            <span>{article.market}</span>
            <span>{article.sector}</span>
          </div>

          {(article.sections || []).map((section, index) => (
            <section key={`${section.heading}-${index}`} className="mb-7">
              <h2 className="font-display text-lg font-bold text-ink md:text-xl">{section.heading}</h2>
              <div className="mt-2 space-y-3">
                {(section.paragraphs || []).map((paragraph, pIndex) => (
                  <p key={pIndex} className="text-[15px] leading-7 text-ink-3 md:text-base">
                    {paragraph}
                  </p>
                ))}
              </div>
            </section>
          ))}

          <p className="mt-10 border-t border-line pt-4 text-xs leading-relaxed text-faint">
            Researched summary compiled from the sources listed beside this article. Retrospective analysis,
            not investment advice.
          </p>
        </article>

        <aside className="space-y-4 md:sticky md:top-20 md:self-start">
          <section className="rounded-xl border border-line-2 bg-paper p-5">
            <h2 className="font-display text-sm font-bold uppercase tracking-[0.2em] text-navy">Sources</h2>
            <ul className="mt-3 space-y-2 text-sm">
              {(article.sources || []).map((source) => (
                <li key={source.url}>
                  <a
                    href={source.url}
                    target="_blank"
                    rel="noopener noreferrer"
                    className="inline-flex items-start gap-1.5 break-words text-navy-2 underline decoration-line-2 underline-offset-2 hover:text-navy"
                  >
                    <ExternalLink className="mt-0.5 h-3.5 w-3.5 shrink-0" />
                    {source.label}
                  </a>
                </li>
              ))}
            </ul>
          </section>

          {article.related_story && (
            <Link
              to={`/stories/${article.related_story}`}
              className="flex min-h-[44px] items-center rounded-xl border border-line-2 bg-paper px-4 text-sm font-semibold text-navy hover:border-navy/50"
            >
              Read the short failure story →
            </Link>
          )}

          {article.pdf && (
            <a
              href={article.pdf}
              target="_blank"
              rel="noopener noreferrer"
              className="flex min-h-[44px] items-center gap-2 rounded-xl border border-line-2 bg-paper px-4 text-sm text-ink-3 hover:border-navy/50 hover:text-navy"
            >
              <FileText className="h-4 w-4" />
              Open the PDF
            </a>
          )}
        </aside>
      </div>
    </PageShell>
  )
}
