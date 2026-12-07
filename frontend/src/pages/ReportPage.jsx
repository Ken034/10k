import { useCallback, useEffect, useRef, useState } from 'react'
import { useNavigate, useParams } from 'react-router-dom'
import { ArrowLeft, Download, Loader2, Printer } from 'lucide-react'
import { fetchReport } from '../services/api'
import { track } from '../services/analytics'
import FollowButton from '../components/FollowButton'
import ReportHeader from '../components/report/ReportHeader'
import SnapshotRail from '../components/report/SnapshotRail'
import FinancialGrid from '../components/report/FinancialGrid'
import DetailRail from '../components/report/DetailRail'
import CompetitiveLandscape from '../components/report/CompetitiveLandscape'
import '../styles/report.css'

// The sheet is a US Letter landscape page (11 x 8.5 in) at design scale, so what
// you see on screen is exactly what the PDF and the printer produce.
const SHEET_WIDTH = 1280
const SHEET_HEIGHT = 989
const PDF_PAGE_W = 792
const PDF_PAGE_H = 612

export default function ReportPage() {
  const { ticker } = useParams()
  const navigate = useNavigate()
  const [report, setReport] = useState(null)
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState(null)
  const [scale, setScale] = useState(1)
  const [pdfState, setPdfState] = useState('idle')
  const viewportRef = useRef(null)
  const sheetRef = useRef(null)

  useEffect(() => {
    let active = true
    setLoading(true)
    setError(null)
    fetchReport(ticker)
      .then((res) => {
        if (active) {
          setReport(res.data)
          track('report_opened', { ticker, market: res.data?.meta?.exchange || 'US' })
        }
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

  useEffect(() => {
    const viewport = viewportRef.current
    if (!viewport) return undefined
    const measure = () => {
      const styles = window.getComputedStyle(viewport)
      const gutter = parseFloat(styles.paddingLeft) + parseFloat(styles.paddingRight)
      const available = viewport.clientWidth - gutter
      setScale(available > 0 ? available / SHEET_WIDTH : 1)
    }
    measure()
    const observer = new ResizeObserver(measure)
    observer.observe(viewport)
    return () => observer.disconnect()
  }, [report])

  const downloadPdf = useCallback(async () => {
    const sheet = sheetRef.current
    if (!sheet || pdfState === 'building') return
    setPdfState('building')
    try {
      const [{ toJpeg }, { jsPDF }] = await Promise.all([
        import('html-to-image'),
        import('jspdf'),
      ])
      const dataUrl = await toJpeg(sheet, {
        quality: 0.92,
        pixelRatio: 2,
        backgroundColor: '#fffdf8',
        width: SHEET_WIDTH,
        height: SHEET_HEIGHT,
        style: { transform: 'none', transformOrigin: 'top left' },
      })
      const pdf = new jsPDF({ orientation: 'landscape', unit: 'pt', format: 'letter' })
      pdf.addImage(dataUrl, 'JPEG', 0, 0, PDF_PAGE_W, PDF_PAGE_H)
      pdf.save(`${ticker.toUpperCase()}-COMLB-report.pdf`)
      track('report_pdf_downloaded', { ticker })
      setPdfState('idle')
    } catch {
      setPdfState('error')
    }
  }, [ticker, pdfState])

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
          <button
            type="button"
            onClick={() => {
              track('report_printed', { ticker })
              window.print()
            }}
            disabled={!report}
            title="Print this page (one Letter landscape page)"
          >
            <Printer className="h-4 w-4" />
            Print
          </button>
          <button
            type="button"
            className="report-primary-btn"
            onClick={downloadPdf}
            disabled={!report || pdfState === 'building'}
          >
            {pdfState === 'building' ? (
              <Loader2 className="h-4 w-4 report-btn-spin" />
            ) : (
              <Download className="h-4 w-4" />
            )}
            {pdfState === 'building' ? 'Building PDF…' : 'Download PDF'}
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
        <>
          <div className="report-viewport" ref={viewportRef}>
            <div
              className="report-frame"
              style={{ width: SHEET_WIDTH * scale, height: SHEET_HEIGHT * scale }}
            >
              <article
                className="report-sheet"
                ref={sheetRef}
                style={{ transform: `scale(${scale})` }}
              >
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
            </div>
          </div>
          <p className="report-page-caption report-no-print" role="status">
            {pdfState === 'error'
              ? 'This browser could not build the PDF — use Print instead, which produces the same one-page layout.'
              : 'Scaled to fit your screen · prints and downloads as one US Letter landscape page (11 × 8.5 in).'}
          </p>
        </>
      ) : null}

      {!loading && !error ? <CompetitiveLandscape ticker={ticker} /> : null}

      <p className="report-page-caption report-no-print">
        Spotted a wrong number?{' '}
        <a
          href="https://docs.google.com/forms/d/e/1FAIpQLSeXqA3Ty2vS4NKAMKVIJ0cq-17-a92GZF9xwoAsl7jkIQlshg/viewform?usp=publish-editor"
          target="_blank"
          rel="noopener noreferrer"
        >
          Tell us
        </a>{' '}
        — data-accuracy reports help every reader.
      </p>
    </div>
  )
}