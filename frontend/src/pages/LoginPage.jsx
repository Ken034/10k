import { useEffect, useState } from 'react'
import { Link, useSearchParams } from 'react-router-dom'
import { ArrowLeft, Mail } from 'lucide-react'
import { fetchMe, requestMagicLink } from '../services/api'

export default function LoginPage() {
  const [params] = useSearchParams()
  const [email, setEmail] = useState('')
  const [status, setStatus] = useState('idle')
  const [message, setMessage] = useState('')
  const [account, setAccount] = useState(null)

  useEffect(() => {
    fetchMe()
      .then((res) => setAccount(res.data))
      .catch(() => {})
  }, [])

  useEffect(() => {
    if (params.get('error') === 'invalid') {
      setStatus('error')
      setMessage('That sign-in link is invalid or has expired. Request a new one below.')
    }
  }, [params])

  const handleSubmit = async (event) => {
    event.preventDefault()
    setStatus('sending')
    setMessage('')
    try {
      await requestMagicLink(email.trim())
      setStatus('sent')
    } catch (err) {
      setStatus('error')
      setMessage(err.response?.data?.detail || 'Could not send the sign-in link. Try again.')
    }
  }

  return (
    <div className="min-h-screen px-4 py-10">
      <div className="max-w-lg mx-auto">
        <Link to="/" className="inline-flex items-center gap-2 text-sm text-muted hover:text-ink-2 mb-8">
          <ArrowLeft className="w-4 h-4" />
          Back to search
        </Link>

        <div className="bg-paper border border-line rounded-2xl p-7 shadow-sheet">
          <div className="flex items-center gap-3 mb-2">
            <div className="p-2.5 bg-navy-tint rounded-xl">
              <Mail className="w-6 h-6 text-navy" />
            </div>
            <div>
              <h1 className="text-2xl font-semibold font-display text-ink">Sign in to COMLB</h1>
              <p className="text-sm text-muted-2">Email-only sign-in. No password to remember.</p>
            </div>
          </div>

          {account ? (
            <div className="mt-6 rounded-xl border border-success/40 bg-success-tint p-4">
              <p className="text-sm text-success">
                You are signed in as <span className="font-semibold">{account.email}</span>.
              </p>
              <Link
                to="/watchlist"
                className="inline-block mt-3 rounded-lg bg-success px-4 py-2 text-sm font-semibold text-white hover:bg-success/90"
              >
                Open my watchlist
              </Link>
            </div>
          ) : status === 'sent' ? (
            <div className="mt-6 rounded-xl border border-navy/40 bg-navy-tint p-4">
              <p className="text-sm font-medium text-navy">Check your inbox</p>
              <p className="text-sm text-muted mt-1">
                We sent a one-time sign-in link to <span className="text-ink-2">{email}</span>. It expires in
                15 minutes.
              </p>
              <button
                type="button"
                onClick={() => setStatus('idle')}
                className="mt-3 text-sm text-navy-2 hover:text-navy-2"
              >
                Use a different email
              </button>
            </div>
          ) : (
            <form onSubmit={handleSubmit} className="mt-6">
              <label htmlFor="email" className="block text-sm font-medium text-ink-3 mb-2">
                Email address
              </label>
              <input
                id="email"
                type="email"
                required
                autoComplete="email"
                value={email}
                onChange={(event) => setEmail(event.target.value)}
                placeholder="you@example.com"
                className="w-full rounded-xl border border-line-2 bg-desk px-4 py-3 text-ink placeholder:text-faint focus:border-navy focus:outline-none"
              />
              <button
                type="submit"
                disabled={status === 'sending'}
                className="mt-4 w-full rounded-xl bg-navy px-4 py-3 text-sm font-semibold text-white hover:bg-navy-2 disabled:opacity-60"
              >
                {status === 'sending' ? 'Sending link…' : 'Email me a sign-in link'}
              </button>
              {message ? <p className="mt-3 text-sm text-danger">{message}</p> : null}
              <p className="mt-4 text-xs leading-relaxed text-muted-2">
                We use the address only to sign you in and to deliver the annual-report alerts you choose to follow.
                You can unsubscribe from any alert with one click.
              </p>
            </form>
          )}
        </div>
      </div>
    </div>
  )
}
