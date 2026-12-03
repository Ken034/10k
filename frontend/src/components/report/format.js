const SYMBOLS = {
  USD: '$',
  HKD: 'HK$',
  CNY: 'RMB ',
  RMB: 'RMB ',
  EUR: '€',
  GBP: '£',
  JPY: '¥',
  KRW: '₩',
  TWD: 'NT$',
  SGD: 'S$',
  INR: '₹',
  AUD: 'A$',
  CAD: 'C$',
  CHF: 'CHF ',
}

export function currencySymbol(code) {
  if (!code) return ''
  return SYMBOLS[String(code).toUpperCase()] || `${code} `
}

export function fmtCompact(value, currency) {
  if (value === null || value === undefined) return '–'
  const sign = value < 0 ? '-' : ''
  const abs = Math.abs(value)
  const symbol = currencySymbol(currency)
  if (abs >= 1e12) return `${sign}${symbol}${(abs / 1e12).toFixed(2)}T`
  if (abs >= 1e9) return `${sign}${symbol}${(abs / 1e9).toFixed(1)}B`
  if (abs >= 1e6) return `${sign}${symbol}${(abs / 1e6).toFixed(1)}M`
  if (abs >= 1e3) return `${sign}${symbol}${(abs / 1e3).toFixed(1)}K`
  return `${sign}${symbol}${abs.toFixed(2)}`
}

export function fmtPrice(value) {
  if (value === null || value === undefined) return '–'
  if (Math.abs(value) >= 1000) return value.toLocaleString('en-US', { maximumFractionDigits: 0 })
  return value.toLocaleString('en-US', { minimumFractionDigits: 2, maximumFractionDigits: 2 })
}

export function fmtMillions(value) {
  if (value === null || value === undefined) return '–'
  return value.toLocaleString('en-US', { maximumFractionDigits: 0 })
}

export function fmtNum(value, digits = 2) {
  if (value === null || value === undefined) return '–'
  return Number(value).toLocaleString('en-US', {
    minimumFractionDigits: digits,
    maximumFractionDigits: digits,
  })
}

export function fmtPct(value, digits = 1) {
  if (value === null || value === undefined) return '–'
  return `${Number(value).toFixed(digits)}%`
}

export function fmtSignedPct(value, digits = 1) {
  if (value === null || value === undefined) return '–'
  const n = Number(value)
  return `${n > 0 ? '+' : ''}${n.toFixed(digits)}%`
}

export function fmtDate(iso) {
  if (!iso) return '–'
  const d = new Date(iso)
  if (Number.isNaN(d.getTime())) return iso
  return d.toLocaleDateString('en-US', { year: 'numeric', month: 'short', day: 'numeric' })
}

export function clampText(value, max = 900) {
  if (!value) return ''
  if (value.length <= max) return value
  return `${value.slice(0, max).trim()}…`
}
