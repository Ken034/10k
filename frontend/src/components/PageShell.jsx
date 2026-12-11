import { Link } from 'react-router-dom'
import { ArrowLeft } from 'lucide-react'

export default function PageShell({ eyebrow, title, description, backTo = '/', backLabel = 'Back to home', children }) {
  return (
    <div className="min-h-screen px-4 pb-10 pt-8 md:pt-12">
      <div className="mx-auto w-full max-w-4xl">
        <Link
          to={backTo}
          className="inline-flex min-h-[44px] items-center gap-2 text-sm text-muted hover:text-navy"
        >
          <ArrowLeft className="h-4 w-4" />
          {backLabel}
        </Link>

        <header className="mb-8 mt-5 max-w-2xl">
          {eyebrow && (
            <div className="mb-3 font-display text-xs font-semibold uppercase tracking-[0.3em] text-navy">
              {eyebrow}
            </div>
          )}
          <h1 className="font-display text-2xl font-bold leading-tight text-ink md:text-3xl">{title}</h1>
          {description && <p className="mt-3 text-sm leading-relaxed text-muted md:text-base">{description}</p>}
        </header>

        {children}
      </div>
    </div>
  )
}
