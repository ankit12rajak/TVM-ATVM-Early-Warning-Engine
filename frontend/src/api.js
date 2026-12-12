async function request(path, options = {}) {
  const res = await fetch(`/api${path}`, {
    headers: options.body ? { 'Content-Type': 'application/json' } : undefined,
    ...options,
    body: options.body ? JSON.stringify(options.body) : undefined,
  })
  if (!res.ok) {
    let detail = res.statusText
    try { detail = (await res.json()).detail ?? detail } catch { /* not json */ }
    throw new Error(typeof detail === 'string' ? detail : JSON.stringify(detail))
  }
  return res.json()
}

export const api = {
  get: (path) => request(path),
  post: (path, body) => request(path, { method: 'POST', body }),
  patch: (path, body) => request(path, { method: 'PATCH', body }),
}

export const STATUS = {
  HEALTHY: { label: 'Healthy', color: '#22c55e' },
  WATCH: { label: 'Watch', color: '#eab308' },
  AT_RISK: { label: 'At risk', color: '#f97316' },
  DOWN: { label: 'Down', color: '#ef4444' },
}
export const STATUS_ORDER = ['DOWN', 'AT_RISK', 'WATCH', 'HEALTHY']

export const COMPONENT_COLORS = {
  PRINTER: '#60a5fa',
  COIN_HOPPER: '#f59e0b',
  NOTE_ACCEPTOR: '#34d399',
  CARD_READER: '#a78bfa',
  TOUCHSCREEN: '#f472b6',
  NETWORK: '#22d3ee',
  POWER: '#f87171',
  SYSTEM: '#94a3b8',
  UNKNOWN: '#64748b',
}

export const COMPONENT_LABELS = {
  PRINTER: 'Ticket printer',
  COIN_HOPPER: 'Coin hopper',
  NOTE_ACCEPTOR: 'Note acceptor',
  CARD_READER: 'Smart-card reader',
  TOUCHSCREEN: 'Touchscreen',
  NETWORK: 'Network / UTS link',
  POWER: 'Power / UPS',
  SYSTEM: 'System',
}

const IST = { timeZone: 'Asia/Kolkata' }
export const fmtTime = (iso) =>
  iso ? new Date(iso).toLocaleString('en-IN', { ...IST, day: '2-digit', month: 'short', hour: '2-digit', minute: '2-digit', hour12: false }) : '—'
export const fmtDay = (iso) =>
  iso ? new Date(iso).toLocaleDateString('en-IN', { ...IST, day: '2-digit', month: 'short' }) : '—'
export const pct = (x, d = 0) => (x == null ? '—' : `${(x * 100).toFixed(d)}%`)
export const ago = (iso, now = Date.now()) => {
  if (!iso) return '—'
  const s = Math.max(0, (now - new Date(iso).getTime()) / 1000)
  if (s < 90) return `${Math.round(s)}s ago`
  if (s < 5400) return `${Math.round(s / 60)} min ago`
  if (s < 129600) return `${Math.round(s / 3600)} h ago`
  return `${Math.round(s / 86400)} d ago`
}
