import { useEffect, useState } from 'react'
import { Link, useNavigate, useSearchParams } from 'react-router-dom'
import { ArrowLeft, Bell, Building2, LogOut, Trash2 } from 'lucide-react'
import { fetchMe, fetchWatchlist, logout, removeWatchlist } from '../services/api'

const MARKET_STYLES = {
  US: 'bg-navy-tint text-navy-2 border-navy/30',
  HK: 'bg-gold-tint text-gold-ink border-gold',
  CN: 'bg-danger-tint text-danger border-danger/30',
}

export default function WatchlistPage() {
  const navigate = useNavigate()
  const [params] = useSearchParams()
  const [account, setAccount] = useState(null)
  const [items, setItems] = useState([])
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState('')
  const [busyTicker, setBusyTicker] = useState('')
  const welcome = params.get('welcome') === '1'

  const load = async () => {
    setLoading(true)
    setError('')
    try {
      const [me, list] = await Promise.all([fetchMe(), fetchWatchlist()])
      setAccount(me.data)
      setItems(list.data?.items || [])
    } catch (err) {
      if (err.response?.status === 401) {
        navigate('/login?next=/watchlist', { replace: true })
      } else {
        setError(err.response?.data?.detail || 'Could not load your watchlist')
      }
    } finally {
      setLoading(false)
    }
  }

  useEffect(() => {
    load()
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [])

  const handleUnfollow = async (item) => {
    setBusyTicker(item.ticker)
    setError('')
    try {
      await removeWatchlist(item.ticker)
      setItems((current) => current.filter((row) => row.ticker !== item.ticker))
    } catch (err) {
      setError(err.response?.data?.detail || 'Could not remove this company')
    } finally {
      setBusyTicker('')
    }
  }

  const handleLogout = async () => {
    try {
      await logout()
    } finally {
      navigate('/')
    }
  }

  return (
    <div className="min-h-screen px-4 py-8">
      <div className="max-w-4xl mx-auto">
        <div className="flex flex-wrap items-center gap-3 mb-8">
          <button
            type="button"
            onClick={() => navigate('/')}
            className="p-2 bg-paper border border-line rounded-xl hover:bg-paper-2 transition-colors"
          >
            <ArrowLeft className="w-5 h-5 text-ink-3" />
          </button>
          <div className="flex-1 min-w-[200px]">
            <h1 className="text-2xl font-semibold font-display text-ink">My watchlist</h1>
            <p className="text-sm text-muted-2">
              {account ? `Signed in as ${account.email}` : 'Save the companies you research. Email alerts are coming soon.'}
            </p>
          </div>
          {account ? (
            <button
              type="button"
              onClick={handleLogout}
              className="inline-flex items-center gap-2 rounded-xl border border-line-2 bg-paper px-3 py-2 text-sm text-ink-3 hover:bg-paper-2"
            >
              <LogOut className="w-4 h-4" />
              Sign out
            </button>
          ) : null}
        </div>

        {welcome ? (
          <div className="mb-5 rounded-xl border border-success/40 bg-success-tint px-4 py-3 text-sm text-success">
            You are signed in. Save companies to your watchlist — email alerts are coming soon and are not yet active.
          </div>
        ) : null}

        {error ? (
          <div className="mb-5 rounded-xl border border-danger/40 bg-danger-tint px-4 py-3 text-sm text-danger">
            {error}
          </div>
        ) : null}

        {loading ? (
          <div className="rounded-2xl border border-line bg-paper p-10 text-center text-muted">
            Loading your watchlist…
          </div>
        ) : items.length === 0 ? (
          <div className="rounded-2xl border border-line bg-paper p-10 text-center">
            <Bell className="w-10 h-10 text-faint mx-auto mb-4" />
            <p className="text-ink-2 font-medium">No companies saved yet</p>
            <p className="text-sm text-muted-2 mt-1 mb-5">
              Open any company or one-page report and choose “Save to watchlist”.
            </p>
            <Link
              to="/"
              className="inline-flex rounded-xl bg-navy px-4 py-2.5 text-sm font-semibold text-white hover:bg-navy-2"
            >
              Find a company
            </Link>
          </div>
        ) : (
          <ul className="space-y-3">
            {items.map((item) => (
              <li
                key={item.ticker}
                className="flex flex-wrap items-center gap-4 rounded-2xl border border-line bg-paper p-4"
              >
                <div className="p-2.5 bg-paper-2 rounded-xl">
                  <Building2 className="w-5 h-5 text-ink-3" />
                </div>
                <div className="flex-1 min-w-[180px]">
                  <div className="flex items-center gap-2">
                    <Link
                      to={`/company/${item.ticker}`}
                      className="text-ink font-semibold hover:text-navy-2"
                    >
                      {item.company_name || item.ticker}
                    </Link>
                    <span
                      className={`rounded-full border px-2 py-0.5 text-[11px] font-medium ${
                        MARKET_STYLES[item.market] || 'bg-paper-2 text-ink-3 border-line-2'
                      }`}
                    >
                      {item.market}
                    </span>
                  </div>
                  <div className="mt-1 flex flex-wrap items-center gap-3 text-xs text-muted-2">
                    <span className="font-mono text-navy">{item.ticker}</span>
                    <Link to={`/company/${item.ticker}/report`} className="hover:text-ink-3">
                      One-page report
                    </Link>
                  </div>
                </div>
                <button
                  type="button"
                  onClick={() => handleUnfollow(item)}
                  disabled={busyTicker === item.ticker}
                  className="inline-flex items-center gap-2 rounded-xl border border-line-2 px-3 py-2 text-sm text-ink-3 hover:border-danger hover:text-danger disabled:opacity-60"
                >
                  <Trash2 className="w-4 h-4" />
                  {busyTicker === item.ticker ? 'Removing…' : 'Remove'}
                </button>
              </li>
            ))}
          </ul>
        )}
      </div>
    </div>
  )
}
