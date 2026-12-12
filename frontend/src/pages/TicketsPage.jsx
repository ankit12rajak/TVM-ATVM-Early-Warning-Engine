import { CheckCircle2, Play } from 'lucide-react'
import { useCallback, useEffect, useState } from 'react'
import { api, COMPONENT_LABELS, fmtTime, pct } from '../api'
import { CompChip } from '../components/bits'

const PRIO = { P1: '#ef4444', P2: '#f97316', P3: '#eab308' }
const OUTCOME = {
  failure_prevented: 'Failure prevented — fixed before breakdown',
  repaired: 'Breakdown repaired',
  no_fault: 'No developing fault at the time',
}

function ResolveForm({ ticket, onDone, onCancel }) {
  const [found, setFound] = useState(true)
  const [cause, setCause] = useState(ticket.component)
  const [notes, setNotes] = useState('')
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState(null)
  const submit = async () => {
    setBusy(true); setError(null)
    try {
      await api.patch(`/tickets/${ticket.id}`, { status: 'resolved', fault_found: found, actual_cause: found ? cause : null, notes })
      onDone()
    } catch (e) { setError(e.message); setBusy(false) }
  }
  return (
    <div className="card" style={{ marginTop: 8, display: 'grid', gap: 8 }}>
      <div className="muted" style={{ fontSize: 12 }}>Technician feedback — trains the next model and measures alert accuracy</div>
      <label style={{ display: 'flex', gap: 14 }}>
        <span><input type="radio" checked={found} onChange={() => setFound(true)} /> Fault found and fixed</span>
        <span><input type="radio" checked={!found} onChange={() => setFound(false)} /> No fault found (false alarm)</span>
      </label>
      {found && (
        <label>Actual cause{' '}
          <select className="sel" value={cause} onChange={(e) => setCause(e.target.value)}>
            {Object.entries(COMPONENT_LABELS).filter(([k]) => k !== 'SYSTEM').map(([k, v]) => <option key={k} value={k}>{v}</option>)}
          </select>
        </label>
      )}
      <textarea className="search" rows={2} placeholder="What was done (optional)" value={notes} onChange={(e) => setNotes(e.target.value)} />
      {error && <div className="err">{error}</div>}
      <div style={{ display: 'flex', gap: 8 }}>
        <button className="btn primary" disabled={busy} onClick={submit}><CheckCircle2 size={15} /> Close work order</button>
        <button className="btn" onClick={onCancel}>Cancel</button>
      </div>
    </div>
  )
}

export default function TicketsPage({ onOpenMachine, refreshKey, onChanged, q = '' }) {
  const [tickets, setTickets] = useState([])
  const [resolving, setResolving] = useState(null)
  const [error, setError] = useState(null)
  const load = useCallback(() => api.get(`/tickets?${q}`).then(setTickets).catch((e) => setError(e.message)), [q])
  useEffect(() => { load() }, [load, refreshKey])

  const start = async (t) => {
    try { await api.patch(`/tickets/${t.id}`, { status: 'in_progress' }); load() } catch (e) { setError(e.message) }
  }
  const active = tickets.filter((t) => t.status !== 'resolved')
  const closed = tickets.filter((t) => t.status === 'resolved')

  const row = (t) => (
    <tr key={t.id}>
      <td><b>{t.number}</b><div><span className="chip" style={{ color: PRIO[t.priority], borderColor: `${PRIO[t.priority]}66`, marginTop: 4 }}>{t.priority}</span></div></td>
      <td><a href="#" onClick={(e) => { e.preventDefault(); onOpenMachine(t.machine_id) }}>{t.machine_id}</a><div className="faint" style={{ fontSize: 12 }}>{t.station_name}</div></td>
      <td><CompChip component={t.component} /><div className="faint" style={{ fontSize: 12, marginTop: 4 }}>{t.down_at_open ? 'breakdown' : `risk ${pct(t.prob_at_open)} when raised`}</div></td>
      <td style={{ maxWidth: 380 }}>
        <div>{t.action}</div>
        <div className="faint" style={{ fontSize: 12 }}>Spare: {t.spare}</div>
        {resolving === t.id && <ResolveForm ticket={t} onCancel={() => setResolving(null)} onDone={() => { setResolving(null); load(); onChanged?.() }} />}
        {t.status === 'resolved' && (
          <div style={{ fontSize: 12, marginTop: 4 }}>
            {t.fault_found ? <span style={{ color: '#22c55e' }}>Fault confirmed: {COMPONENT_LABELS[t.actual_cause]}</span> : <span style={{ color: '#eab308' }}>No fault found</span>}
            {t.sim_outcome && <span className="faint"> · {OUTCOME[t.sim_outcome] ?? t.sim_outcome}</span>}
          </div>
        )}
      </td>
      <td>{t.technician}</td>
      <td className="num faint" style={{ whiteSpace: 'nowrap' }}>{fmtTime(t.opened_ts)}<div>due {fmtTime(t.due_ts)}</div></td>
      <td style={{ whiteSpace: 'nowrap' }}>
        {t.status === 'open' && <button className="btn" onClick={() => start(t)}><Play size={14} /> Start</button>}
        {t.status !== 'resolved' && resolving !== t.id && <button className="btn primary" style={{ marginLeft: 6 }} onClick={() => setResolving(t.id)}><CheckCircle2 size={14} /> Resolve</button>}
        {t.status === 'resolved' && <span className="muted">closed {fmtTime(t.closed_ts)}</span>}
      </td>
    </tr>
  )

  const head = <thead><tr><th>Work order</th><th>Machine</th><th>Component</th><th>Job</th><th>Technician</th><th>Opened / due</th><th /></tr></thead>
  return (
    <div className="page">
      <h2>Maintenance work orders</h2>
      <div className="sub">Raised from alerts or the machine panel. Closing one records the repair: the machine's risk is recalculated straight away.</div>
      {error && <div className="err">{error}</div>}
      <div className="side-title">Active ({active.length})</div>
      <div className="panel" style={{ marginBottom: 20 }}>
        <table className="table">{head}<tbody>{active.length ? active.map(row) : <tr><td colSpan={7} className="empty">No active work orders. Raise one from an alert or a machine.</td></tr>}</tbody></table>
      </div>
      <div className="side-title">Closed ({closed.length})</div>
      <div className="panel">
        <table className="table">{head}<tbody>{closed.length ? closed.map(row) : <tr><td colSpan={7} className="empty">None yet.</td></tr>}</tbody></table>
      </div>
    </div>
  )
}
