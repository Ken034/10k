import { useEffect } from 'react'
import { Routes, Route, useLocation } from 'react-router-dom'
import LandingPage from './pages/LandingPage'
import CompanyPage from './pages/CompanyPage'
import ReportPage from './pages/ReportPage'
import LoginPage from './pages/LoginPage'
import WatchlistPage from './pages/WatchlistPage'
import BusinessFailurePage from './pages/BusinessFailurePage'
import StoriesPage from './pages/StoriesPage'
import StoryDetailPage from './pages/StoryDetailPage'
import ValueRadarPage from './pages/ValueRadarPage'
import ArticlePage from './pages/ArticlePage'
import FounderPage from './pages/FounderPage'
import SiteHeader from './components/SiteHeader'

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
  const { pathname } = useLocation()
  const showChrome = !pathname.startsWith('/company/') && !pathname.startsWith('/login')

  return (
    <>
      <RouteMeta />
      {showChrome && <SiteHeader />}
      <div className={showChrome ? 'pb-16 md:pb-0' : ''}>
        <Routes>
          <Route path="/" element={<LandingPage />} />
          <Route path="/company/:ticker" element={<CompanyPage />} />
          <Route path="/company/:ticker/report" element={<ReportPage />} />
          <Route path="/business-failure" element={<BusinessFailurePage />} />
          <Route path="/stories" element={<StoriesPage />} />
          <Route path="/stories/:slug" element={<StoryDetailPage />} />
          <Route path="/value-radar" element={<ValueRadarPage />} />
          <Route path="/articles/:slug" element={<ArticlePage />} />
          <Route path="/founders/:slug" element={<FounderPage />} />
          <Route path="/login" element={<LoginPage />} />
          <Route path="/watchlist" element={<WatchlistPage />} />
        </Routes>
      </div>
    </>
  )
}

export default App
