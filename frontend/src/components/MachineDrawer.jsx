import { Wrench, X } from 'lucide-react'
import { useEffect, useState } from 'react'
import {
  Area, AreaChart, Bar, BarChart, CartesianGrid, ComposedChart, Legend, Line, ReferenceLine,
  ResponsiveContainer, Tooltip, XAxis, YAxis,
} from 'recharts'
import { api, COMPONENT_COLORS, COMPONENT_LABELS, fmtDay, fmtTime, pct } from '../api'
import { CompChip, HealthRing, ProbBar, StatusChip, statusColor } from './bits'

const axis = { stroke: '#5d6f88', fontSize: 11, tickLine: false }
const grid = <CartesianGrid stroke="#233145" strokeDasharray="3 3" vertical={false} />
const tip = { contentStyle: { background: '#1c2737', border: '1px solid #2c3d55', borderRadius: 6, fontSize: 12 }, labelStyle: { color: '#8a9bb3' } }

export default function MachineDrawer({ machineId, onClose, onTicket, refreshKey }) {
  const [data, setData] = useState(null)
  const [error, setError] = useState(null)
  const [busy, setBusy] = useState(false)

  useEffect(() => {
    let cancel = false
    Promise.all([
      api.get(`/machines/${machineId}`),
      api.get(`/machines/${machineId}/health-history?days=14`),
      api.get(`/machines/${machineId}/events-daily?days=14`),
      api.get(`/machines/${machineId}/transactions?days=14`),
      api.get(`/logs?machine_id=${machineId}&limit=60&level=WARN,ERROR,CRITICAL`),
      api.get(`/tickets?machine_id=${machineId}&status=open,in_progress`).catch(() => []),
    ])
      .then(([m, hist, events, txns, logs, tickets]) => !cancel && setData({ m, hist, events, txns, logs, tickets }))
      .catch((e) => !cancel && setError(e.message))
    return () => { cancel = true }
  }, [machineId, refreshKey])

  if (error) return <aside className="drawer"><div className="drawer-body err">{error}</div></aside>
  if (!data) return <aside className="drawer"><div className="drawer-body muted">Loading {machineId}…</div></aside>

  const { m, hist, events, txns, logs, tickets } = data
  const h = m.health ?? {}
  const thr = h.alert_threshold ?? 0.5
  const comps = h.components ?? []
  const risky = comps.filter((c) => c.down || c.prob >= thr / 2)
  const focus = risky[0] ?? comps[0]
  const compsInEvents = Object.keys(COMPONENT_COLORS).filter((c) => events.some((e) => e[c]))

  const createTicket = async (component) => {
    setBusy(true)
    try {
      await api.post('/tickets', { machine_id: m.id, component, source: 'drawer' })
      onTicket?.()
    } catch (e) { setError(e.message) } finally { setBusy(false) }
  }

  return (
    <aside className="drawer" aria-label={`Details for ${m.id}`}>
      <div className="drawer-head">
        <HealthRing score={h.health_score} status={h.status} size={58} />
        <div style={{ flex: 1 }}>
          <div className="title">{m.id} <StatusChip status={h.status} /></div>
          <div className="station">{m.station_name} · {m.line} · {m.kind} · {m.vendor} · firmware {m.firmware}</div>
        </div>
        <button className="icon-btn" onClick={onClose} aria-label="Close"><X size={18} /></button>
      </div>

      <div className="drawer-body">
        <div className="grid-4">
          <div className="mini"><div className="v" style={{ color: statusColor(h.status) }}>{h.health_score ?? '—'}</div><div className="l">Health score</div></div>
          <div className="mini"><div className="v">{h.status === 'DOWN' ? '0' : h.rul_days ?? '—'}<small className="muted"> d</small></div><div className="l">Est. days to failure</div></div>
          <div className="mini"><div className="v">{pct(h.txn_fail_rate_24h, 1)}</div><div className="l">Failed txns (24 h)</div></div>
          <div className="mini"><div className="v">{pct(h.anomaly_score)}</div><div className="l">Anomaly score</div></div>
        </div>

        {focus && (
          <div className="card">
            <h3>Early warning</h3>
            <div style={{ display: 'flex', alignItems: 'center', gap: 10, marginBottom: 8, flexWrap: 'wrap' }}>
              <CompChip component={focus.component} />
              <b style={{ color: focus.down ? '#ef4444' : focus.prob >= thr ? '#f97316' : '#e6edf6' }}>
                {focus.down ? 'Failed — needs repair now' : `${pct(focus.prob)} chance of failure within 7 days · ~${focus.rul_days} days left`}
              </b>
            </div>
            {focus.reasons?.length > 0 && (
              <div style={{ marginBottom: 10 }}>
                <div className="muted" style={{ fontSize: 12, marginBottom: 2 }}>Why the model thinks so</div>
                {focus.reasons.map((r) => (
                  <div className="reason" key={r.feature}>
                    <div className="imp"><div className="bar-fill" style={{ width: `${Math.min(100, r.impact * 25)}%`, background: '#f97316' }} /></div>
                    <span>{r.text}</span>
                  </div>
                ))}
              </div>
            )}
            <div className="action-box">
              <b>Recommended action:</b> {focus.action}<br />
              <span className="muted">Spare to carry: {focus.spare}</span>
            </div>
            <div style={{ marginTop: 10, display: 'flex', gap: 8, alignItems: 'center' }}>
              {tickets.some((t) => t.component === focus.component) ? (
                <span className="muted">Work order already open for this component.</span>
              ) : (
                <button className="btn primary" disabled={busy} onClick={() => createTicket(focus.component)}>
                  <Wrench size={15} /> Create work order
                </button>
              )}
            </div>
          </div>
        )}

        <div className="card">
          <h3>Component risk (next 7 days)</h3>
          <table className="comp-table">
            <thead><tr><th>Component</th><th style={{ width: '38%' }}>Failure probability</th><th>Est. days left</th><th>Events 24 h</th><th>vs normal</th></tr></thead>
            <tbody>
              {comps.map((c) => (
                <tr key={c.component}>
                  <td><CompChip component={c.component} /></td>
                  <td><ProbBar p={c.prob} threshold={thr} down={c.down} /></td>
                  <td className="num">{c.down ? '—' : c.rul_days}</td>
                  <td className="num">{c.events_24h}</td>
                  <td className="num" style={{ color: c.trend_3d >= 2 ? '#f97316' : undefined }}>{c.trend_3d}×</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>

        <div className="grid-2">
          <div className="card">
            <h3>Health score, 14 days</h3>
            <ResponsiveContainer width="100%" height={170}>
              <AreaChart data={hist.map((x) => ({ day: fmtDay(x.ts), score: x.health_score }))} margin={{ left: -22, right: 6, top: 6 }}>
                {grid}
                <XAxis dataKey="day" {...axis} interval="preserveStartEnd" />
                <YAxis domain={[0, 100]} {...axis} />
                <ReferenceLine y={80} stroke="#22c55e55" strokeDasharray="4 4" />
                <ReferenceLine y={50} stroke="#f9731655" strokeDasharray="4 4" />
                <Tooltip {...tip} />
                <Area dataKey="score" stroke={statusColor(h.status)} fill={`${statusColor(h.status)}33`} strokeWidth={2} />
              </AreaChart>
            </ResponsiveContainer>
          </div>
          <div className="card">
            <h3>Warnings &amp; errors per day</h3>
            <ResponsiveContainer width="100%" height={170}>
              <BarChart data={events.map((e) => ({ ...e, day: e.day.slice(5) }))} margin={{ left: -22, right: 6, top: 6 }}>
                {grid}
                <XAxis dataKey="day" {...axis} interval="preserveStartEnd" />
                <YAxis {...axis} allowDecimals={false} />
                <Tooltip {...tip} formatter={(v, n) => [v, COMPONENT_LABELS[n] ?? n]} />
                {compsInEvents.map((c) => <Bar key={c} dataKey={c} stackId="a" fill={COMPONENT_COLORS[c]} />)}
              </BarChart>
            </ResponsiveContainer>
          </div>
        </div>

        <div className="card">
          <h3>Tickets issued and failure rate per day</h3>
          <ResponsiveContainer width="100%" height={180}>
            <ComposedChart data={txns.map((t) => ({ day: fmtDay(t.day), issued: t.issued, fail: +(t.fail_rate * 100).toFixed(2) }))} margin={{ left: -8, right: -8, top: 6 }}>
              {grid}
              <XAxis dataKey="day" {...axis} interval="preserveStartEnd" />
              <YAxis yAxisId="l" {...axis} />
              <YAxis yAxisId="r" orientation="right" {...axis} unit="%" />
              <Tooltip {...tip} />
              <Legend wrapperStyle={{ fontSize: 12 }} />
              <Bar yAxisId="l" dataKey="issued" name="Tickets issued" fill="#38bdf855" />
              <Line yAxisId="r" dataKey="fail" name="Failed %" stroke="#f97316" strokeWidth={2} dot={false} />
            </ComposedChart>
          </ResponsiveContainer>
        </div>

        <div className="card">
          <h3>Recent warnings &amp; errors (NLP-tagged)</h3>
          <div className="log-list">
            {logs.length === 0 && <div className="muted">No warnings.</div>}
            {logs.map((l) => (
              <div className="log-row" key={l.id}>
                <span className="faint num">{fmtTime(l.ts)}</span>
                <span className={`lvl ${l.level}`}>{l.level}</span>
                <span>
                  {l.code && <span className="mono faint">[{l.code}] </span>}
                  {l.message}{' '}
                  <CompChip component={l.component} />
                  {l.component_source === 'nlp' && <span className="faint" style={{ fontSize: 11 }}> NLP {pct(l.component_conf)}</span>}
                </span>
              </div>
            ))}
          </div>
        </div>

        <div className="card">
          <h3>Maintenance history</h3>
          {m.maintenance.length === 0 && <div className="muted">No maintenance records.</div>}
          <table className="comp-table">
            <tbody>
              {m.maintenance.map((x) => (
                <tr key={x.id}>
                  <td className="faint num" style={{ width: 110 }}>{fmtTime(x.closed_ts)}</td>
                  <td style={{ width: 90 }}>{x.type}</td>
                  <td>{x.component ? <CompChip component={x.component} /> : '—'}</td>
                  <td className="muted">{x.technician}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </div>
    </aside>
  )
}
