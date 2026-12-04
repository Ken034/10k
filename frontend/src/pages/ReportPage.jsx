import { useCallback, useEffect, useRef, useState } from 'react'
import { useNavigate, useParams } from 'react-router-dom'
import {
  ArrowLeft,
  Maximize,
  Minimize,
  Printer,
  RotateCcw,
  StretchHorizontal,
  ZoomIn,
  ZoomOut,
} from 'lucide-react'
import { fetchReport } from '../services/api'
import { track } from '../services/analytics'
import FollowButton from '../components/FollowButton'
import ReportHeader from '../components/report/ReportHeader'
import SnapshotRail from '../components/report/SnapshotRail'
import FinancialGrid from '../components/report/FinancialGrid'
import DetailRail from '../components/report/DetailRail'
import CompetitiveLandscape from '../components/report/CompetitiveLandscape'
import '../styles/report.css'

const SHEET_WIDTH = 1280
const ZOOM_STEPS = [25, 50, 60, 70, 80, 90, 100, 110, 125, 150, 175, 200, 250, 300]
const ZOOM_MIN = ZOOM_STEPS[0]
const ZOOM_MAX = ZOOM_STEPS[ZOOM_STEPS.length - 1]
const ZOOM_KEY = 'comlb.reportZoom'

const clampZoom = (value) => Math.min(ZOOM_MAX, Math.max(ZOOM_MIN, Math.round(value)))

function readStoredZoomRaw() {
  try {
    return window.localStorage.getItem(ZOOM_KEY)
  } catch {
    return null
  }
}

function readStoredZoom() {
  const stored = Number(readStoredZoomRaw())
  return Number.isFinite(stored) && stored >= ZOOM_MIN && stored <= ZOOM_MAX ? stored : 100
}

export default function ReportPage() {
  const { ticker } = useParams()
  const navigate = useNavigate()
  const [report, setReport] = useState(null)
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState(null)
  const [zoom, setZoom] = useState(readStoredZoom)
  const [fullscreen, setFullscreen] = useState(false)
  const [immersive, setImmersive] = useState(false)
  const pageRef = useRef(null)
  const viewportRef = useRef(null)
  const storedAtMount = useRef(readStoredZoomRaw())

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
    try {
      window.localStorage.setItem(ZOOM_KEY, String(zoom))
    } catch {
      /* private mode: zoom simply resets next visit */
    }
  }, [zoom])

  const stepZoom = useCallback((direction) => {
    setZoom((current) => {
      if (direction > 0) {
        return ZOOM_STEPS.find((step) => step > current) ?? ZOOM_MAX
      }
      const lower = ZOOM_STEPS.filter((step) => step < current)
      return lower.length ? lower[lower.length - 1] : ZOOM_MIN
    })
  }, [])

  const fitWidth = useCallback(() => {
    const viewport = viewportRef.current
    if (!viewport) return
    const styles = window.getComputedStyle(viewport)
    const gutter = parseFloat(styles.paddingLeft) + parseFloat(styles.paddingRight)
    const available = viewport.clientWidth - gutter
    setZoom(clampZoom((available / SHEET_WIDTH) * 100))
  }, [])

  useEffect(() => {
    if (report && storedAtMount.current === null) fitWidth()
  }, [report, fitWidth])

  const toggleFullscreen = useCallback(() => {
    const page = pageRef.current
    if (!page) return
    if (document.fullscreenElement) {
      document.exitFullscreen().catch(() => {})
      return
    }
    if (immersive) {
      setImmersive(false)
      return
    }
    if (page.requestFullscreen) {
      page.requestFullscreen().catch(() => setImmersive(true))
    } else {
      setImmersive(true)
    }
  }, [immersive])

  useEffect(() => {
    const onChange = () => setFullscreen(Boolean(document.fullscreenElement))
    document.addEventListener('fullscreenchange', onChange)
    return () => document.removeEventListener('fullscreenchange', onChange)
  }, [])

  useEffect(() => {
    const viewport = viewportRef.current
    if (!viewport) return undefined
    const onWheel = (event) => {
      if (!event.ctrlKey && !event.metaKey) return
      event.preventDefault()
      setZoom((current) => clampZoom(current + (event.deltaY < 0 ? 10 : -10)))
    }
    viewport.addEventListener('wheel', onWheel, { passive: false })
    return () => viewport.removeEventListener('wheel', onWheel)
  }, [report])

  useEffect(() => {
    const onKey = (event) => {
      const target = event.target
      if (
        target instanceof HTMLElement &&
        (target.tagName === 'INPUT' || target.tagName === 'TEXTAREA' || target.isContentEditable)
      ) {
        return
      }
      if (event.metaKey || event.ctrlKey || event.altKey) return
      if (event.key === '+' || event.key === '=') {
        event.preventDefault()
        stepZoom(1)
      } else if (event.key === '-' || event.key === '_') {
        event.preventDefault()
        stepZoom(-1)
      } else if (event.key === '0') {
        event.preventDefault()
        setZoom(100)
      } else if (event.key === 'f' || event.key === 'F') {
        event.preventDefault()
        toggleFullscreen()
      }
    }
    window.addEventListener('keydown', onKey)
    return () => window.removeEventListener('keydown', onKey)
  }, [stepZoom, toggleFullscreen])

  useEffect(() => {
    if (!immersive) return undefined
    const onEscape = (event) => {
      if (event.key === 'Escape') setImmersive(false)
    }
    window.addEventListener('keydown', onEscape)
    return () => window.removeEventListener('keydown', onEscape)
  }, [immersive])

  const isFull = fullscreen || immersive
  const zoomDisabled = !report || loading

  return (
    <div
      className={`report-page${immersive ? ' is-immersive' : ''}`}
      ref={pageRef}
    >
      <div className="report-toolbar report-no-print">
        <button type="button" onClick={() => navigate(`/company/${ticker}`)}>
          <ArrowLeft className="h-4 w-4" />
          Back to company
        </button>
        <div className="report-toolbar-title">One-page equity report</div>
        <div className="report-toolbar-actions">
          <div className="report-zoom" role="group" aria-label="Report zoom">
            <button
              type="button"
              onClick={() => stepZoom(-1)}
              disabled={zoomDisabled || zoom <= ZOOM_MIN}
              title="Zoom out (−)"
              aria-label="Zoom out"
            >
              <ZoomOut className="h-4 w-4" />
            </button>
            <button
              type="button"
              className="report-zoom-value"
              onClick={() => setZoom(100)}
              disabled={zoomDisabled}
              title="Reset to 100% (0)"
            >
              {zoom}%
            </button>
            <button
              type="button"
              onClick={() => stepZoom(1)}
              disabled={zoomDisabled || zoom >= ZOOM_MAX}
              title="Zoom in (+)"
              aria-label="Zoom in"
            >
              <ZoomIn className="h-4 w-4" />
            </button>
            <button
              type="button"
              className="report-zoom-fit"
              onClick={fitWidth}
              disabled={zoomDisabled}
              title="Fit the sheet to the window width"
            >
              <StretchHorizontal className="h-4 w-4" />
              Fit
            </button>
          </div>
          <FollowButton
            ticker={ticker}
            companyName={report?.meta?.name}
            variant="report"
          />
          <button
            type="button"
            className="report-print-btn"
            onClick={() => {
              track('report_printed', { ticker })
              window.print()
            }}
            disabled={!report}
          >
            <Printer className="h-4 w-4" />
            Print report
          </button>
          <button
            type="button"
            onClick={toggleFullscreen}
            title={isFull ? 'Exit fullscreen (F or Esc)' : 'Fullscreen (F)'}
            aria-pressed={isFull}
          >
            {isFull ? <Minimize className="h-4 w-4" /> : <Maximize className="h-4 w-4" />}
            {isFull ? 'Exit full screen' : 'Full screen'}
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
        <div className="report-viewport" ref={viewportRef}>
          <article className="report-sheet" style={{ zoom: zoom / 100 }}>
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
      ) : null}

      {!loading && !error ? <CompetitiveLandscape ticker={ticker} /> : null}

      <p className="report-zoom-hint report-no-print">
        Fine print too small? Zoom with the controls above, Ctrl/⌘ + scroll over the sheet, or press
        + / − / 0. F toggles full screen. Printing always uses the original one-page scale.
      </p>

      <p className="report-zoom-hint report-no-print">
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