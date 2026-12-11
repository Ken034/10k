import { useEffect, useState } from 'react'
import { Link, useParams } from 'react-router-dom'
import { ExternalLink } from 'lucide-react'
import PageShell from '../components/PageShell'
import { fetchFounder } from '../services/api'

export default function FounderPage() {
  const { slug } = useParams()
  const [founder, setFounder] = useState(null)
  const [loading, setLoading] = useState(true)
  const [failed, setFailed] = useState(false)

  useEffect(() => {
    let cancelled = false
    setLoading(true)
    setFailed(false)
    fetchFounder(slug)
      .then(({ data }) => !cancelled && setFounder(data))
      .catch(() => !cancelled && setFailed(true))
      .finally(() => !cancelled && setLoading(false))
    return () => {
      cancelled = true
    }
  }, [slug])

  if (loading) {
    return (
      <PageShell eyebrow="Founder profile" title="Loading profile…" backTo="/" backLabel="Back to home">
        <p className="text-sm text-muted">Fetching the profile…</p>
      </PageShell>
    )
  }

  if (failed || !founder) {
    return (
      <PageShell eyebrow="Founder profile" title="Profile not found" backTo="/" backLabel="Back to home">
        <p className="rounded-xl border border-line-2 bg-paper p-6 text-sm text-muted">
          This founder profile is not available. <Link to="/" className="font-semibold text-navy">Return home</Link>.
        </p>
      </PageShell>
    )
  }

  return (
    <PageShell
      eyebrow={`${founder.company} · ${founder.years}`}
      title={founder.name}
      description={founder.summary}
      backTo={founder.related_story ? `/stories/${founder.related_story}` : '/'}
      backLabel={founder.related_story ? 'Back to the story' : 'Back to home'}
    >
      <div className="grid gap-6 md:grid-cols-[minmax(0,1fr)_260px]">
        <article className="min-w-0">
          <div className="mb-6 flex flex-wrap items-center gap-3 text-xs text-muted-2">
            <span className="rounded-full border border-line-2 bg-paper-3 px-2.5 py-1 font-semibold uppercase tracking-wide text-ink-3">
              Founder profile
            </span>
            <span>{founder.role}</span>
            <span>{founder.reading_minutes} min read</span>
            <span>{founder.market}</span>
            <span>{founder.sector}</span>
          </div>

          {(founder.sections || []).map((section, index) => (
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
            Researched summary compiled from the sources listed beside this profile. Retrospective analysis,
            not investment advice.
          </p>
        </article>

        <aside className="space-y-4 md:sticky md:top-20 md:self-start">
          <section className="rounded-xl border border-line-2 bg-paper p-5">
            <h2 className="font-display text-sm font-bold uppercase tracking-[0.2em] text-navy">Sources</h2>
            <ul className="mt-3 space-y-2 text-sm">
              {(founder.sources || []).map((source) => (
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

          {founder.related_story && (
            <Link
              to={`/stories/${founder.related_story}`}
              className="flex min-h-[44px] items-center rounded-xl border border-line-2 bg-paper px-4 text-sm font-semibold text-navy hover:border-navy/50"
            >
              Read the related failure story →
            </Link>
          )}
        </aside>
      </div>
    </PageShell>
  )
}
