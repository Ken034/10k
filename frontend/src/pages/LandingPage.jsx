import { useEffect } from 'react'
import { Link, useNavigate } from 'react-router-dom'
import { BookOpen, Mail, Newspaper } from 'lucide-react'
import SearchBar from '../components/SearchBar'
import ValueScreen from '../components/ValueScreen'
import FeedSection from '../components/FeedSection'
import { warmUpBackend } from '../services/api'
import { track } from '../services/analytics'

const SAMPLES = [
  { ticker: 'AAPL', label: 'Apple', market: 'US' },
  { ticker: '0700.HK', label: 'Tencent', market: 'HK' },
  { ticker: '600519.SS', label: 'Kweichow Moutai', market: 'CN' },
]

export default function LandingPage() {
  const navigate = useNavigate()

  // Wake up backend immediately so it's ready when user searches
  useEffect(() => {
    warmUpBackend()
  }, [])

  const handleSearch = (ticker) => {
    navigate(`/company/${ticker}`)
  }

  return (
    <div className="min-h-screen flex flex-col items-center px-4 py-12 relative">
      <div className="flex-1 flex flex-col items-center justify-center w-full">
        <div className="text-center mb-10 max-w-2xl">
          <div className="font-display text-sm font-semibold uppercase tracking-[0.3em] text-navy mb-5">
            COMLB
          </div>
          <span className="inline-block rounded-full border border-success/40 bg-success-tint px-3 py-1 text-xs font-semibold uppercase tracking-wide text-success mb-4">
            Free beta
          </span>
          <h1 className="text-3xl md:text-4xl font-bold font-display text-ink mb-4">
            Research US, Hong Kong and China stocks in one place
          </h1>
          <p className="text-lg text-muted mx-auto">
            Explore up to ten years of financial history, company milestones and peer comparisons.
            Open a printable company report — no account required.
          </p>
        </div>

        <div className="w-full max-w-2xl">
          <SearchBar onSearch={handleSearch} />
        </div>

        <div className="mt-8 flex flex-wrap items-center justify-center gap-3 text-sm">
          <span className="text-muted-2">Try a sample report:</span>
          {SAMPLES.map((sample) => (
            <Link
              key={sample.ticker}
              to={`/company/${sample.ticker}/report`}
              onClick={() => track('sample_report_clicked', { ticker: sample.ticker, market: sample.market })}
              className="rounded-xl border border-line-2 bg-paper px-4 py-2 text-ink-2 hover:border-navy/50 hover:text-navy-2 transition-colors"
            >
              {sample.label} <span className="text-muted-2 font-mono text-xs">{sample.ticker}</span>
            </Link>
          ))}
        </div>

        <div className="mt-5 flex flex-wrap items-center justify-center gap-5 text-sm">
          <Link
            to="/stories"
            className="inline-flex items-center gap-2 text-muted transition-colors hover:text-navy"
          >
            <Newspaper className="h-4 w-4" />
            Failure stories
          </Link>
          <Link
            to="/business-failure"
            className="inline-flex items-center gap-2 text-muted transition-colors hover:text-navy"
          >
            <BookOpen className="h-4 w-4" />
            Business Failure case studies
          </Link>
        </div>
      </div>

      <FeedSection />

      <ValueScreen />

      <p className="mt-10 max-w-2xl text-center text-xs text-faint">
        Sources: U.S. SEC EDGAR · Yahoo Finance · AKShare (HKEX/CNINFO/Eastmoney public sources) ·
        Wikipedia (CC BY-SA 4.0) · Frankfurter / ECB exchange rates.
        Informational purposes only — not investment advice.
      </p>

      {/* Contact Us */}
      <a
        href="https://docs.google.com/forms/d/e/1FAIpQLSeXqA3Ty2vS4NKAMKVIJ0cq-17-a92GZF9xwoAsl7jkIQlshg/viewform?usp=publish-editor"
        target="_blank"
        rel="noopener noreferrer"
        className="fixed bottom-24 right-4 z-20 flex items-center gap-2 rounded-full border border-line-2 bg-paper-2 px-4 py-2 text-sm text-ink-3 shadow-sheet transition-colors hover:bg-paper-3 md:bottom-6 md:right-6"
      >
        <Mail className="w-4 h-4" />
        Contact Us
      </a>
    </div>
  )
}
