import { Routes, Route } from 'react-router-dom'
import LandingPage from './pages/LandingPage'
import CompanyPage from './pages/CompanyPage'
import ReportPage from './pages/ReportPage'

function App() {
  return (
    <Routes>
      <Route path="/" element={<LandingPage />} />
      <Route path="/company/:ticker" element={<CompanyPage />} />
      <Route path="/company/:ticker/report" element={<ReportPage />} />
    </Routes>
  )
}

export default App
