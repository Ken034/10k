import { useNavigate } from 'react-router-dom'
import { ArrowLeft, Download, FileText } from 'lucide-react'

const CASES = [
  {
    id: '01',
    company: 'Kodak',
    subtitle: 'Digital transition and the 2012 Chapter 11',
    period: '1975–2014',
    href: '/business-failure/kodak.pdf',
    file: '01_Kodak.pdf',
    summary:
      'Digital capture and sharing let customers keep the photograph without buying film or prints. Kodak tried to replace its shrinking film-and-chemicals cash engine with digital, graphics and inkjet businesses, but the replacement cash never covered its commitments and it filed Chapter 11 in January 2012.',
  },
  {
    id: '10',
    company: 'RadioShack',
    subtitle: 'From 7,309 retail locations to two Chapter 11 filings',
    period: '2011–2017',
    href: '/business-failure/radioshack.pdf',
    file: '10_RadioShack.pdf',
    summary:
      'Carriers moved handset subsidies, activations and foot traffic to their own stores and online channels while RadioShack carried 4,400-plus leases sized for pre-smartphone traffic. Rescue financing capped the store closures it needed, and the chain filed Chapter 11 in February 2015, then again in 2017.',
  },
]

export default function BusinessFailurePage() {
  const navigate = useNavigate()

  return (
    <div className="min-h-screen px-4 py-10">
      <div className="mx-auto w-full max-w-4xl">
        <button
          type="button"
          onClick={() => navigate('/')}
          className="inline-flex items-center gap-2 text-sm text-muted hover:text-navy transition-colors"
        >
          <ArrowLeft className="h-4 w-4" />
          Back to search
        </button>

        <header className="mt-8 mb-10 max-w-2xl">
          <div className="font-display text-sm font-semibold uppercase tracking-[0.3em] text-navy mb-3">
            COMLB Research
          </div>
          <h1 className="text-2xl md:text-3xl font-bold font-display text-ink mb-3">Business Failure</h1>
          <p className="text-sm md:text-base text-muted">
            Retrospective case studies of strong businesses that failed — what their cash engine was,
            how it weakened, and why the chosen fixes did not replace it.
          </p>
        </header>

        <div className="grid gap-5 md:grid-cols-2">
          {CASES.map((item) => (
            <article
              key={item.id}
              className="flex flex-col rounded-xl border border-line-2 bg-paper p-6 shadow-sheet"
            >
              <div className="flex items-center justify-between gap-3">
                <span className="text-xs font-semibold uppercase tracking-[0.2em] text-navy">Case {item.id}</span>
                <span className="text-xs text-faint">{item.period}</span>
              </div>

              <h2 className="mt-3 text-xl font-bold font-display text-ink">{item.company}</h2>
              <p className="mt-1 text-sm text-muted">{item.subtitle}</p>

              <div className="mt-4 flex-1">
                <p className="text-xs font-semibold uppercase tracking-wide text-muted-2">What went wrong</p>
                <p className="mt-1.5 text-sm leading-relaxed text-ink-3">{item.summary}</p>
              </div>

              <div className="mt-6 flex flex-wrap items-center gap-3">
                <a
                  href={item.href}
                  target="_blank"
                  rel="noopener noreferrer"
                  className="inline-flex items-center gap-2 rounded-xl bg-navy px-4 py-2 text-sm font-semibold text-paper hover:bg-navy-2 transition-colors"
                >
                  <FileText className="h-4 w-4" />
                  Read case (PDF)
                </a>
                <a
                  href={item.href}
                  download={item.file}
                  className="inline-flex items-center gap-1.5 text-xs text-muted-2 hover:text-navy transition-colors"
                >
                  <Download className="h-3.5 w-3.5" />
                  {item.file}
                </a>
              </div>
            </article>
          ))}
        </div>

        <p className="mt-10 text-xs text-faint">
          Retrospective analysis, not a historical forecast or investment advice. Case PDFs open in a new tab.
        </p>
      </div>
    </div>
  )
}
