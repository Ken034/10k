import { useEffect } from 'react'
import { Routes, Route, useLocation } from 'react-router-dom'
import LandingPage from './pages/LandingPage'
import CompanyPage from './pages/CompanyPage'
import ReportPage from './pages/ReportPage'
import LoginPage from './pages/LoginPage'
import WatchlistPage from './pages/WatchlistPage'
import BusinessFailurePage from './pages/BusinessFailurePage'

const BASE_URL = 'https://www.comlb29.com'

function RouteMeta() {
  const { pathname } = useLocation()
  useEffect(() => {
    let canonical = document.querySelector('link[rel="canonical"]')
    if (!canonical) {
      canonical = document.createElement('link')
      canonical.rel = 'canonical'
      document.head.appendChild(canonical)
    }
    canonical.href = BASE_URL + pathname

    const noindex = pathname.startsWith('/login') || pathname.startsWith('/watchlist')
    let robots = document.querySelector('meta[name="robots"]')
    if (noindex) {
      if (!robots) {
        robots = document.createElement('meta')
        robots.name = 'robots'
        document.head.appendChild(robots)
      }
      robots.content = 'noindex, nofollow'
    } else if (robots) {
      robots.remove()
    }
  }, [pathname])
  return null
}

function App() {
  return (
    <>
      <RouteMeta />
      <Routes>
        <Route path="/" element={<LandingPage />} />
        <Route path="/company/:ticker" element={<CompanyPage />} />
        <Route path="/company/:ticker/report" element={<ReportPage />} />
        <Route path="/business-failure" element={<BusinessFailurePage />} />
        <Route path="/login" element={<LoginPage />} />
        <Route path="/watchlist" element={<WatchlistPage />} />
      </Routes>
    </>
  )
}

export default App
