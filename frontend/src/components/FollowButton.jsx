import { useEffect, useState } from 'react'
import { useLocation, useNavigate } from 'react-router-dom'
import { Bell, Check } from 'lucide-react'
import { addWatchlist, fetchMe, fetchWatchlist, removeWatchlist } from '../services/api'

const VARIANTS = {
  report: '',
  amber:
    'inline-flex items-center gap-2 rounded-xl border border-emerald-500/40 bg-emerald-500/10 px-4 py-2.5 text-sm font-medium text-emerald-200 hover:bg-emerald-500/20 transition-colors disabled:opacity-60',
}

export default function FollowButton({ ticker, companyName, variant = 'amber', className = '' }) {
  const navigate = useNavigate()
  const location = useLocation()
  const [authed, setAuthed] = useState(null)
  const [following, setFollowing] = useState(false)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')

  useEffect(() => {
    let active = true
    Promise.all([fetchMe(), fetchWatchlist()])
      .then(([, list]) => {
        if (!active) return
        setAuthed(true)
        const items = list.data?.items || []
        setFollowing(items.some((item) => item.ticker?.toUpperCase() === ticker?.toUpperCase()))
      })
      .catch((err) => {
        if (!active) return
        if (err.response?.status === 401) {
          setAuthed(false)
        } else {
          setError(err.response?.data?.detail || 'Could not load your watchlist')
        }
      })
    return () => {
      active = false
    }
  }, [ticker])

  const handleClick = async () => {
    if (busy) return
    if (authed === false) {
      navigate(`/login?next=${encodeURIComponent(location.pathname)}`)
      return
    }
    if (!authed) return

    setBusy(true)
    setError('')
    try {
      if (following) {
        await removeWatchlist(ticker)
        setFollowing(false)
      } else {
        await addWatchlist(ticker, companyName)
        setFollowing(true)
      }
    } catch (err) {
      if (err.response?.status === 401) {
        setAuthed(false)
        navigate(`/login?next=${encodeURIComponent(location.pathname)}`)
      } else {
        setError(err.response?.data?.detail || 'Could not update your watchlist')
      }
    } finally {
      setBusy(false)
    }
  }

  const label = following ? 'Saved to watchlist' : 'Save to watchlist'
  const classes = variant === 'report' ? className : `${VARIANTS[variant] || VARIANTS.amber} ${className}`

  return (
    <button
      type="button"
      onClick={handleClick}
      disabled={busy || authed === null}
      title={error || (authed === false ? 'Sign in to save to your watchlist' : 'Email alerts coming soon — watchlist saving is active')}
      className={classes}
    >
      {following ? <Check className="w-4 h-4" /> : <Bell className="w-4 h-4" />}
      {busy ? 'Updating…' : label}
    </button>
  )
}
