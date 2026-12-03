import { useEffect, useState } from 'react'
import { useNavigate, useParams } from 'react-router-dom'
import { ArrowLeft, Printer } from 'lucide-react'
import { fetchReport } from '../services/api'
import FollowButton from '../components/FollowButton'
import ReportHeader from '../components/report/ReportHeader'
import SnapshotRail from '../components/report/SnapshotRail'
import FinancialGrid from '../components/report/FinancialGrid'
import DetailRail from '../components/report/DetailRail'
import CompetitiveLandscape from '../components/report/CompetitiveLandscape'
import '../styles/report.css'

export default function ReportPage() {
  const { ticker } = useParams()
  const navigate = useNavigate()
  const [report, setReport] = useState(null)
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState(null)

  useEffect(() => {
    let active = true
    setLoading(true)
    setError(null)
    fetchReport(ticker)
      .then((res) => {
        if (active) setReport(res.data)
      })
      .catch((err) => {
        if (active) setError(err.response?.data?.detail || 'Failed to load the report')
      })
      .finally(() => {
        if (active) setLoading(false)
      })
    return () => {
      active = false
    }
  }, [ticker])

  return (
    <div className="report-page">
      <div className="report-toolbar report-no-print">
        <button type="button" onClick={() => navigate(`/company/${ticker}`)}>
          <ArrowLeft className="h-4 w-4" />
          Back to company
        </button>
        <div className="report-toolbar-title">One-page equity report</div>
        <div className="report-toolbar-actions">
          <FollowButton
            ticker={ticker}
            companyName={report?.meta?.name}
            variant="report"
          />
          <button type="button" onClick={() => window.print()} disabled={!report}>
            <Printer className="h-4 w-4" />
            Print report
          </button>
        </div>
      </div>

      {loading ? (
        <div className="report-state">
          <div className="report-spinner" />
          <p>Building the report…</p>
          <small>Statements come from SEC EDGAR / AKShare; the quote comes from Yahoo Finance.</small>
        </div>
      ) : null}

      {error ? (
        <div className="report-state report-error">
          <p>{error}</p>
          <button type="button" onClick={() => navigate(`/company/${ticker}`)}>
            Return to company page
          </button>
        </div>
      ) : null}

      {report && !loading && !error ? (
        <article className="report-sheet">
          <ReportHeader report={report} />
          <div className="report-body">
            <SnapshotRail report={report} />
            <FinancialGrid report={report} />
            <DetailRail report={report} />
          </div>
          <footer className="report-sheet-footer">
            <span>
              {report.meta.ticker} · {report.meta.name}
            </span>
            <span>
              Generated {new Date(report.meta.as_of).toLocaleString('en-US', {
                year: 'numeric',
                month: 'short',
                day: 'numeric',
                hour: '2-digit',
                minute: '2-digit',
              })}{' '}
              · COMLB
            </span>
          </footer>
        </article>
      ) : null}

      {!loading && !error ? <CompetitiveLandscape ticker={ticker} /> : null}
    </div>
  )
}
