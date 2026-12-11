import { Link, NavLink } from 'react-router-dom'
import { BookOpen, Home, ListChecks, Newspaper, Radar } from 'lucide-react'

const LINKS = [
  { to: '/', label: 'Home', icon: Home, end: true },
  { to: '/stories', label: 'Stories', icon: Newspaper },
  { to: '/value-radar', label: 'Value Radar', short: 'Radar', icon: Radar },
  { to: '/business-failure', label: 'Case files', short: 'Cases', icon: BookOpen },
  { to: '/watchlist', label: 'Watchlist', short: 'Watch', icon: ListChecks },
]

const linkClass = ({ isActive }) =>
  `inline-flex min-h-[44px] items-center rounded-lg px-3 text-sm transition-colors ${
    isActive ? 'bg-navy-tint font-semibold text-navy' : 'text-muted hover:text-navy'
  }`

export default function SiteHeader() {
  return (
    <>
      <header className="sticky top-0 z-30 border-b border-line bg-paper/95 backdrop-blur">
        <div className="mx-auto flex h-14 w-full max-w-6xl items-center justify-between gap-4 px-4">
          <Link to="/" className="flex min-h-[44px] items-center gap-2">
            <span className="font-display text-sm font-bold uppercase tracking-[0.3em] text-navy">COMLB</span>
            <span className="hidden text-xs text-faint sm:inline">US · HK · China research</span>
          </Link>
          <nav className="hidden items-center gap-1 md:flex" aria-label="Primary">
            {LINKS.map((link) => (
              <NavLink key={link.to} to={link.to} end={link.end} className={linkClass}>
                {link.label}
              </NavLink>
            ))}
          </nav>
        </div>
      </header>

      <nav
        className="fixed inset-x-0 bottom-0 z-40 border-t border-line bg-paper pb-[env(safe-area-inset-bottom)] md:hidden"
        aria-label="Primary mobile"
      >
        <div className="mx-auto grid max-w-lg grid-cols-5">
          {LINKS.map((link) => {
            const Icon = link.icon
            return (
              <NavLink
                key={link.to}
                to={link.to}
                end={link.end}
                className={({ isActive }) =>
                  `flex min-h-[56px] flex-col items-center justify-center gap-1 px-1 text-[11px] ${
                    isActive ? 'bg-navy-tint font-semibold text-navy' : 'text-muted'
                  }`
                }
              >
                <Icon className="h-5 w-5" aria-hidden="true" />
                <span>{link.short || link.label}</span>
              </NavLink>
            )
          })}
        </div>
      </nav>
    </>
  )
}
