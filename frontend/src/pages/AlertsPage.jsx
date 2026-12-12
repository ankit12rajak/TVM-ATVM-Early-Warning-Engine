import { Check, Wrench, X } from 'lucide-react'
import { useCallback, useEffect, useState } from 'react'
import { api, fmtTime, pct } from '../api'
import { CompChip } from '../components/bits'

const SEV = { critical: '#ef4444', high: '#f97316', medium: '#eab308' }

export default function AlertsPage({ onOpenMachine, refreshKey, onChanged, q = '' }) {
  const [alerts, setAlerts] = useState([])
  const [stats, setStats] = useState(null)
  const [view, setView] = useState('open,acknowledged')
  const [busy, setBusy] = useState(null)
  const [error, setError] = useState(null)

  const load = useCallback(() => {
    Promise.all([api.get(`/alerts?status=${view}&${q}`), api.get(`/alerts/stats?${q}`)])
      .then(([a, s]) => { setAlerts(a); setStats(s) })
      .catch((e) => setError(e.message))
  }, [view, q])
  useEffect(() => { load() }, [load, refreshKey])

  const act = async (id, fn) => {
    setBusy(id); setError(null)
    try { await fn(); load(); onChanged?.() } catch (e) { setError(e.message) } finally { setBusy(null) }
  }

  return (
    <div className="page">
      <h2>Early-warning alerts</h2>
      <div className="sub">Raised automatically when a component's 7-day failure probability crosses the alert threshold, or when it breaks down. Acknowledge, raise a work order, or dismiss as a false alarm (that feedback is recorded).</div>
      <div className="grid-4" style={{ marginBottom: 16 }}>
        <div className="stat"><div className="v" style={{ color: '#f97316' }}>{stats?.open ?? '—'}</div><div className="l">Open</div></div>
        <div className="stat"><div className="v">{stats?.acknowledged ?? '—'}</div><div className="l">Acknowledged / work order raised</div></div>
        <div className="stat"><div className="v" style={{ color: '#22c55e' }}>{stats?.confirmed ?? '—'}</div><div className="l">Confirmed by technicians</div></div>
        <div className="stat"><div className="v">{stats?.field_precision == null ? '—' : pct(stats.field_precision)}</div><div className="l">Field precision (confirmed / judged)</div></div>
      </div>
      <div className="toolbar">
        {[['open,acknowledged', 'Active'], ['resolved,auto_resolved,dismissed', 'Closed'], ['all', 'All']].map(([v, l]) => (
          <button key={v} className={`chip-btn ${view === v ? 'on' : ''}`} onClick={() => setView(v)}>{l}</button>
        ))}
      </div>
      {error && <div className="err">{error}</div>}
      <div className="panel">
        <table className="table">
          <thead><tr><th>Severity</th><th>Machine</th><th>Component</th><th>Risk</th><th>Why</th><th>Raised</th><th>Status</th><th style={{ width: 250 }} /></tr></thead>
          <tbody>
            {alerts.length === 0 && <tr><td colSpan={8} className="empty">No alerts.</td></tr>}
            {alerts.map((a) => (
              <tr key={a.id}>
                <td><span className="chip" style={{ color: SEV[a.severity], borderColor: `${SEV[a.severity]}66` }}>{a.severity}</span></td>
                <td><a href="#" onClick={(e) => { e.preventDefault(); onOpenMachine(a.machine_id) }}>{a.machine_id}</a><div className="faint" style={{ fontSize: 12 }}>{a.station_name}</div></td>
                <td><CompChip component={a.component} /></td>
                <td className="num" style={{ whiteSpace: 'nowrap' }}>
                  {a.type === 'breakdown' ? <b style={{ color: '#ef4444' }}>FAILED</b> : <><b>{pct(a.prob)}</b> <span className="faint">· ~{a.rul_days} d</span></>}
                  {a.escalated_ts && <div className="faint" style={{ fontSize: 11 }}>warned {fmtTime(a.created_ts)}</div>}
                </td>
                <td style={{ maxWidth: 360 }} className="muted">{a.reasons?.[0]?.text ?? '—'}</td>
                <td className="faint num" style={{ whiteSpace: 'nowrap' }}>{fmtTime(a.created_ts)}</td>
                <td>{a.status.replace('_', ' ')}{a.feedback && <div className="faint" style={{ fontSize: 11 }}>{a.feedback.replace('_', ' ')}</div>}</td>
                <td style={{ whiteSpace: 'nowrap' }}>
                  {['open', 'acknowledged'].includes(a.status) && (
                    <div style={{ display: 'flex', gap: 6 }}>
                      {!a.ticket_id && (
                        <button className="btn primary" disabled={busy === a.id}
                          onClick={() => act(a.id, () => api.post('/tickets', { machine_id: a.machine_id, component: a.component, alert_id: a.id, source: 'alert' }))}>
                          <Wrench size={14} /> Work order
                        </button>
                      )}
                      {a.status === 'open' && (
                        <button className="btn" title="Acknowledge" disabled={busy === a.id} onClick={() => act(a.id, () => api.patch(`/alerts/${a.id}`, { status: 'acknowledged' }))}><Check size={14} /></button>
                      )}
                      {!a.ticket_id && (
                        <button className="btn" title="Dismiss as false alarm" disabled={busy === a.id} onClick={() => act(a.id, () => api.patch(`/alerts/${a.id}`, { status: 'dismissed' }))}><X size={14} /></button>
                      )}
                      {a.ticket_id && <span className="muted" style={{ fontSize: 12 }}>work order raised</span>}
                    </div>
                  )}
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </div>
  )
}
