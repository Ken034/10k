import axios from 'axios'

const API_BASE = import.meta.env.VITE_API_BASE || ''

const api = axios.create({
  baseURL: `${API_BASE}/api`,
  timeout: 120000,
  withCredentials: true,
})

export const fetchCompany = (ticker) => api.get(`/company/${ticker}`)
export const fetchReport = (ticker) => api.get(`/company/${ticker}/report`)
export const fetchPeers = (ticker, { limit = 6, extra } = {}) =>
  api.get(`/company/${ticker}/peers`, { params: { limit, ...(extra ? { extra } : {}) } })
export const fetchRecentFilings = () => api.get('/filings/recent')
export const fetchValueScreen = () => api.get('/screen/value')
export const searchCompanies = (query) => api.get(`/company/search?q=${encodeURIComponent(query)}`)

export const requestMagicLink = (email) => api.post('/auth/request-link', { email })
export const fetchMe = () => api.get('/me')
export const logout = () => api.post('/auth/logout')
export const fetchWatchlist = () => api.get('/watchlist')
export const addWatchlist = (ticker, companyName) =>
  api.post(`/watchlist/${encodeURIComponent(ticker)}`, { company_name: companyName || null })
export const removeWatchlist = (ticker) => api.delete(`/watchlist/${encodeURIComponent(ticker)}`)

// Fire-and-forget ping to wake up Render free-tier backend from sleep
export const warmUpBackend = () => {
  api.get('/health').catch(() => {})
}
