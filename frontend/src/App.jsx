import { Routes, Route } from 'react-router-dom'
import LandingPage from './pages/LandingPage'
import CompanyPage from './pages/CompanyPage'
import ReportPage from './pages/ReportPage'
import LoginPage from './pages/LoginPage'
import WatchlistPage from './pages/WatchlistPage'

function App() {
  return (
    <Routes>
      <Route path="/" element={<LandingPage />} />
      <Route path="/company/:ticker" element={<CompanyPage />} />
      <Route path="/company/:ticker/report" element={<ReportPage />} />
      <Route path="/login" element={<LoginPage />} />
      <Route path="/watchlist" element={<WatchlistPage />} />
    </Routes>
  )
}

export default App
