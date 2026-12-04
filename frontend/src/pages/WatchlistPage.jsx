import { useEffect, useState } from 'react'
import { Link, useNavigate, useSearchParams } from 'react-router-dom'
import { ArrowLeft, Bell, Building2, LogOut, Trash2 } from 'lucide-react'
import { fetchMe, fetchWatchlist, logout, removeWatchlist } from '../services/api'

const MARKET_STYLES = {
  US: 'bg-blue-500/15 text-blue-300 border-blue-500/30',
  HK: 'bg-amber-500/15 text-amber-300 border-amber-500/30',
  CN: 'bg-rose-500/15 text-rose-300 border-rose-500/30',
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
            className="p-2 bg-slate-900 border border-slate-800 rounded-xl hover:bg-slate-800 transition-colors"
          >
            <ArrowLeft className="w-5 h-5 text-slate-300" />
          </button>
          <div className="flex-1 min-w-[200px]">
            <h1 className="text-2xl font-semibold text-slate-100">My watchlist</h1>
            <p className="text-sm text-slate-500">
              {account ? `Signed in as ${account.email}` : 'Save the companies you research. Email alerts are coming soon.'}
            </p>
          </div>
          {account ? (
            <button
              type="button"
              onClick={handleLogout}
              className="inline-flex items-center gap-2 rounded-xl border border-slate-700 bg-slate-900 px-3 py-2 text-sm text-slate-300 hover:bg-slate-800"
            >
              <LogOut className="w-4 h-4" />
              Sign out
            </button>
          ) : null}
        </div>

        {welcome ? (
          <div className="mb-5 rounded-xl border border-emerald-700/50 bg-emerald-900/20 px-4 py-3 text-sm text-emerald-200">
            You are signed in. Save companies to your watchlist — email alerts are coming soon and are not yet active.
          </div>
        ) : null}

        {error ? (
          <div className="mb-5 rounded-xl border border-rose-800 bg-rose-900/20 px-4 py-3 text-sm text-rose-200">
            {error}
          </div>
        ) : null}

        {loading ? (
          <div className="rounded-2xl border border-slate-800 bg-slate-900 p-10 text-center text-slate-400">
            Loading your watchlist…
          </div>
        ) : items.length === 0 ? (
          <div className="rounded-2xl border border-slate-800 bg-slate-900 p-10 text-center">
            <Bell className="w-10 h-10 text-slate-600 mx-auto mb-4" />
            <p className="text-slate-200 font-medium">No companies saved yet</p>
            <p className="text-sm text-slate-500 mt-1 mb-5">
              Open any company or one-page report and choose “Save to watchlist”.
            </p>
            <Link
              to="/"
              className="inline-flex rounded-xl bg-blue-600 px-4 py-2.5 text-sm font-semibold text-white hover:bg-blue-500"
            >
              Find a company
            </Link>
          </div>
        ) : (
          <ul className="space-y-3">
            {items.map((item) => (
              <li
                key={item.ticker}
                className="flex flex-wrap items-center gap-4 rounded-2xl border border-slate-800 bg-slate-900 p-4"
              >
                <div className="p-2.5 bg-slate-800 rounded-xl">
                  <Building2 className="w-5 h-5 text-slate-300" />
                </div>
                <div className="flex-1 min-w-[180px]">
                  <div className="flex items-center gap-2">
                    <Link
                      to={`/company/${item.ticker}`}
                      className="text-slate-100 font-semibold hover:text-blue-300"
                    >
                      {item.company_name || item.ticker}
                    </Link>
                    <span
                      className={`rounded-full border px-2 py-0.5 text-[11px] font-medium ${
                        MARKET_STYLES[item.market] || 'bg-slate-800 text-slate-300 border-slate-700'
                      }`}
                    >
                      {item.market}
                    </span>
                  </div>
                  <div className="mt-1 flex flex-wrap items-center gap-3 text-xs text-slate-500">
                    <span className="font-mono text-blue-400">{item.ticker}</span>
                    <Link to={`/company/${item.ticker}/report`} className="hover:text-slate-300">
                      One-page report
                    </Link>
                  </div>
                </div>
                <button
                  type="button"
                  onClick={() => handleUnfollow(item)}
                  disabled={busyTicker === item.ticker}
                  className="inline-flex items-center gap-2 rounded-xl border border-slate-700 px-3 py-2 text-sm text-slate-300 hover:border-rose-700 hover:text-rose-300 disabled:opacity-60"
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
