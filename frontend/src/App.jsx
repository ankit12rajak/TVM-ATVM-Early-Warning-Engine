import { BarChart3, Bell, BookOpen, ClipboardList, Map as MapIcon, MapPin, Pause, Play, ScrollText } from 'lucide-react'
import { useCallback, useEffect, useRef, useState } from 'react'
import { ago, api, pct, STATUS, STATUS_ORDER } from './api'
import AlertsPage from './pages/AlertsPage'
import CodesPage from './pages/CodesPage'
import LogsPage from './pages/LogsPage'
import MapPage from './pages/MapPage'
import ModelsPage from './pages/ModelsPage'
import TicketsPage from './pages/TicketsPage'

const NAV = [
  { id: 'map', label: 'Fleet map', icon: MapIcon },
  { id: 'alerts', label: 'Alerts', icon: Bell, badge: 'open_alerts' },
  { id: 'tickets', label: 'Work orders', icon: ClipboardList, badge: 'open_tickets' },
  { id: 'logs', label: 'Log explorer', icon: ScrollText },
  { id: 'codes', label: 'Error codes', icon: BookOpen },
  { id: 'models', label: 'AI models', icon: BarChart3 },
]

const clockFmt = new Intl.DateTimeFormat('en-IN', {
  timeZone: 'Asia/Kolkata', weekday: 'short', day: '2-digit', month: 'short', year: 'numeric',
  hour: '2-digit', minute: '2-digit', second: '2-digit', hour12: false,
})

/** WebSocket to the backend; reconnects automatically. */
function useLiveSocket(onMessage) {
  const [connected, setConnected] = useState(false)
  const handler = useRef(onMessage)
  handler.current = onMessage
  useEffect(() => {
    let ws, timer, ping, closed = false
    const connect = () => {
      ws = new WebSocket(`${location.protocol === 'https:' ? 'wss' : 'ws'}://${location.host}/ws`)
      ws.onopen = () => { setConnected(true); ping = setInterval(() => ws.readyState === 1 && ws.send('ping'), 20000) }
      ws.onmessage = (e) => { try { handler.current(JSON.parse(e.data)) } catch { /* ignore */ } }
      ws.onclose = () => { setConnected(false); clearInterval(ping); if (!closed) timer = setTimeout(connect, 2000) }
    }
    connect()
    return () => { closed = true; clearTimeout(timer); clearInterval(ping); ws?.close() }
  }, [])
  return connected
}

/** Current time, updated every second. */
function useNow() {
  const [now, setNow] = useState(Date.now())
  useEffect(() => { const t = setInterval(() => setNow(Date.now()), 1000); return () => clearInterval(t) }, [])
  return now
}

export default function App() {
  const [page, setPage] = useState('map')
  const [states, setStates] = useState([])
  const [stateId, setStateId] = useState(() => localStorage.getItem('ews.state') || 'WB')
  const [machines, setMachines] = useState([])
  const [summary, setSummary] = useState(null)
  const [history, setHistory] = useState({})
  const [statusFilter, setStatusFilter] = useState('ALL')
  const [selectedId, setSelectedId] = useState(null)
  const [refreshKey, setRefreshKey] = useState(0)
  const [error, setError] = useState(null)
  const [live, setLive] = useState({ running: false })
  const [toasts, setToasts] = useState([])
  const loading = useRef(false)
  const now = useNow()

  const stateInfo = states.find((s) => s.id === stateId)
  const q = stateId === 'ALL' ? '' : `state=${stateId}`

  const load = useCallback(async () => {
    if (loading.current) return
    loading.current = true
    try {
      const [m, s, h] = await Promise.all([api.get(`/machines?${q}`), api.get(`/fleet/summary?${q}`), api.get(`/fleet/history?days=14&${q}`)])
      setMachines(m); setSummary(s); setHistory(h); setError(null)
      setRefreshKey((k) => k + 1)
    } catch (e) { setError(e.message) } finally { loading.current = false }
  }, [q])

  useEffect(() => {
    api.get('/states').then(setStates).catch(() => {})
    api.get('/live').then(setLive).catch(() => {})
  }, [])

  useEffect(() => {
    localStorage.setItem('ews.state', stateId)
    setSelectedId(null)
    setStatusFilter('ALL')
    load()
    const t = setInterval(load, 60000)
    return () => clearInterval(t)
  }, [stateId, load])

  const connected = useLiveSocket((msg) => {
    if (msg.type === 'hello' && msg.live) setLive(msg.live)
    if (msg.type === 'catching_up') setLive((l) => ({ ...l, running: true, catching_up: true }))
    if (msg.type === 'tick') {
      setLive((l) => ({ ...l, running: true, catching_up: false, clock: msg.clock }))
      const mine = (msg.alerts ?? []).filter((a) => stateId === 'ALL' || machines.some((m) => m.id === a.machine_id))
      if (mine.length) {
        const items = mine.map((a) => ({ ...a, key: `${a.id}` }))
        setToasts((t) => [...t, ...items].slice(-3))
        items.forEach((a) => setTimeout(() => setToasts((t) => t.filter((x) => x.key !== a.key)), 9000))
      }
      if (msg.scored) load()
    }
    if (['tickets_changed', 'alerts_changed', 'retrained'].includes(msg.type)) load()
  })

  const toggleLive = async () => {
    try { setLive(await api.post('/live', { running: !live.running })) } catch (e) { setError(e.message) }
  }

  const openMachine = (id) => { setPage('map'); setSelectedId(id) }
  const scoredAt = summary?.as_of ? new Date(summary.as_of).getTime() : null

  return (
    <div className="app">
      <nav className="sidebar">
        <div className="logo" title="TVM / ATVM Early Warning">EW</div>
        {NAV.map(({ id, label, icon: Icon, badge }) => (
          <button key={id} className={`nav-btn ${page === id ? 'active' : ''}`} onClick={() => setPage(id)} aria-label={label}>
            <Icon size={20} />
            {badge && summary?.[badge] > 0 && <span className="badge">{summary[badge]}</span>}
            <span className="tip">{label}</span>
          </button>
        ))}
      </nav>

      <header className="topbar">
        <h1>TVM / ATVM Early Warning<small>Log &amp; error-code NLP engine</small></h1>
        <label className="state-pick" title="Show machines of this state">
          <MapPin size={15} />
          <select value={stateId} onChange={(e) => setStateId(e.target.value)} aria-label="State">
            {states.map((s) => <option key={s.id} value={s.id}>{s.name} {s.machines ? `(${s.machines})` : '— no machines'}</option>)}
            <option value="ALL">All states ({states.reduce((a, s) => a + s.machines, 0)})</option>
          </select>
        </label>
        <div className="spacer" />
        <div className="kpi-strip">
          {STATUS_ORDER.map((s) => (
            <button key={s} className={`kpi-pill ${statusFilter === s ? 'active' : ''}`} title={STATUS[s].label}
              onClick={() => { setPage('map'); setStatusFilter(statusFilter === s ? 'ALL' : s) }}>
              <span className="dot" style={{ background: STATUS[s].color }} />
              <b className="num">{summary?.by_status?.[s] ?? 0}</b> <span className="lbl">{STATUS[s].label}</span>
            </button>
          ))}
        </div>
        <button className={`btn ${live.running ? '' : 'primary'}`} onClick={toggleLive}
          title={live.running ? 'Pause the live log feed' : 'Resume the live log feed'}>
          {live.running ? <Pause size={14} /> : <Play size={14} />} {live.running ? 'Pause' : 'Go live'}
        </button>
        <div className={`live clock ${connected && live.running ? 'on' : ''}`}
          title={scoredAt ? `Health scores updated ${ago(scoredAt, now)}` : ''}>
          <span className="dot" />
          {error ? <span className="err" style={{ padding: 0 }}>API offline</span> : (
            <span>
              <b className="num">{clockFmt.format(now)}</b> IST
              <span className="sub">
                {live.catching_up ? 'Live · catching up…' : live.running ? `Live · scored ${ago(scoredAt, now)}` : 'Paused'}
              </span>
            </span>
          )}
        </div>
      </header>

      <main className="main">
        {page === 'map' && (
          <MapPage machines={machines} history={history} summary={summary} statusFilter={statusFilter}
            setStatusFilter={setStatusFilter} selectedId={selectedId} setSelectedId={setSelectedId}
            now={now} onTicket={load} refreshKey={refreshKey} stateId={stateId} stateInfo={stateInfo} states={states} />
        )}
        {page === 'alerts' && <AlertsPage onOpenMachine={openMachine} refreshKey={refreshKey} onChanged={load} q={q} />}
        {page === 'tickets' && <TicketsPage onOpenMachine={openMachine} refreshKey={refreshKey} onChanged={load} q={q} />}
        {page === 'logs' && <LogsPage machines={machines} onOpenMachine={openMachine} q={q} />}
        {page === 'codes' && <CodesPage />}
        {page === 'models' && <ModelsPage />}
      </main>

      <div style={{ position: 'fixed', right: 18, bottom: 18, display: 'grid', gap: 8, zIndex: 3000 }}>
        {toasts.map((t) => (
          <div key={t.key} className="toast" style={{ position: 'static', cursor: 'pointer', borderLeftColor: t.type === 'breakdown' ? '#ef4444' : '#f97316' }}
            onClick={() => openMachine(t.machine_id)}>
            <b>{t.type === 'breakdown' ? 'Breakdown' : 'Early warning'}: {t.machine_id}</b>
            <div className="muted">{t.label}{t.type === 'breakdown' ? ' failed' : ` — ${pct(t.prob)} chance of failure in 7 days`} · {t.station_name}</div>
          </div>
        ))}
      </div>
    </div>
  )
}
