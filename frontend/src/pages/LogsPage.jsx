import { Search } from 'lucide-react'
import { useEffect, useState } from 'react'
import { api, COMPONENT_LABELS, fmtTime, pct } from '../api'
import { CompChip } from '../components/bits'

const EXAMPLES = ['printer overheating', 'coin stuck', 'server connection lost', 'battery problem', 'card not detected']

export default function LogsPage({ machines, onOpenMachine, q: stateQ = '' }) {
  const [mode, setMode] = useState('semantic')
  const [q, setQ] = useState('')
  const [machine, setMachine] = useState('')
  const [component, setComponent] = useState('')
  const [level, setLevel] = useState('')
  const [result, setResult] = useState({ templates: [], logs: [] })
  const [loading, setLoading] = useState(false)
  const [error, setError] = useState(null)

  const run = async (query = q) => {
    setLoading(true); setError(null)
    try {
      if (mode === 'semantic' && query.trim()) {
        const p = new URLSearchParams(stateQ)
        p.set('q', query); p.set('limit', '150')
        if (machine) p.set('machine_id', machine)
        setResult(await api.get(`/nlp/search?${p}`))
      } else {
        const p = new URLSearchParams(stateQ)
        p.set('limit', '200')
        if (machine) p.set('machine_id', machine)
        if (component) p.set('component', component)
        if (level) p.set('level', level)
        if (query.trim()) p.set('q', query)
        setResult({ templates: [], logs: await api.get(`/logs?${p}`) })
      }
    } catch (e) { setError(e.message) } finally { setLoading(false) }
  }

  useEffect(() => { run('') }, [mode, machine, component, level, stateQ]) // eslint-disable-line react-hooks/exhaustive-deps

  return (
    <div className="page">
      <h2>Log explorer</h2>
      <div className="sub">Search by meaning (the NLP finds messages that say the same thing in different words) or filter by exact text and fields.</div>
      <div className="toolbar">
        <select className="sel" value={mode} onChange={(e) => setMode(e.target.value)} aria-label="Search mode">
          <option value="semantic">Semantic (NLP)</option>
          <option value="keyword">Keyword / filters</option>
        </select>
        <input className="search" placeholder={mode === 'semantic' ? 'Describe the problem, e.g. "coin stuck"' : 'Keyword'} value={q}
          onChange={(e) => setQ(e.target.value)} onKeyDown={(e) => e.key === 'Enter' && run()} aria-label="Search text" />
        <button className="btn primary" onClick={() => run()}><Search size={15} /> Search</button>
        <select className="sel" value={machine} onChange={(e) => setMachine(e.target.value)} aria-label="Machine">
          <option value="">All machines</option>
          {machines.map((m) => <option key={m.id} value={m.id}>{m.id}</option>)}
        </select>
        {mode === 'keyword' && (
          <>
            <select className="sel" value={component} onChange={(e) => setComponent(e.target.value)} aria-label="Component">
              <option value="">All components</option>
              {Object.entries(COMPONENT_LABELS).map(([k, v]) => <option key={k} value={k}>{v}</option>)}
            </select>
            <select className="sel" value={level} onChange={(e) => setLevel(e.target.value)} aria-label="Level">
              <option value="">All levels</option>
              <option value="WARN,ERROR,CRITICAL">Warnings and worse</option>
              <option value="ERROR,CRITICAL">Errors and worse</option>
              <option value="CRITICAL">Critical</option>
            </select>
          </>
        )}
      </div>
      {mode === 'semantic' && (
        <div className="toolbar">
          <span className="muted">Try:</span>
          {EXAMPLES.map((e) => <button key={e} className="chip-btn" onClick={() => { setQ(e); run(e) }}>{e}</button>)}
        </div>
      )}
      {error && <div className="err">{error}</div>}
      {result.templates?.length > 0 && (
        <div className="panel" style={{ padding: 12, marginBottom: 14 }}>
          <div className="muted" style={{ fontSize: 12, marginBottom: 6 }}>Matching message templates (meaning similarity)</div>
          {result.templates.map((t) => (
            <div key={t.template_id} style={{ display: 'flex', gap: 10, fontSize: 13, padding: '3px 0' }}>
              <span className="num" style={{ width: 44, color: '#38bdf8' }}>{pct(t.similarity)}</span>
              <span className="mono">{t.template}</span>
            </div>
          ))}
        </div>
      )}
      <div className="panel">
        <table className="table">
          <thead><tr><th>Time (IST)</th><th>Machine</th><th>Level</th><th>Code</th><th>Message</th><th>Component (how found)</th></tr></thead>
          <tbody>
            {loading && <tr><td colSpan={6} className="muted">Loading…</td></tr>}
            {!loading && result.logs.length === 0 && <tr><td colSpan={6} className="empty">No log lines found.</td></tr>}
            {!loading && result.logs.map((l) => (
              <tr key={l.id} className="click" onClick={() => onOpenMachine(l.machine_id)}>
                <td className="num faint" style={{ whiteSpace: 'nowrap' }}>{fmtTime(l.ts)}</td>
                <td style={{ whiteSpace: 'nowrap' }}>{l.machine_id}</td>
                <td><span className={`lvl ${l.level}`}>{l.level}</span></td>
                <td className="mono faint">{l.code ?? '—'}</td>
                <td>{l.message}</td>
                <td style={{ whiteSpace: 'nowrap' }}>
                  <CompChip component={l.component} />{' '}
                  <span className="faint" style={{ fontSize: 11 }}>
                    {l.component_source === 'code' ? 'error code' : l.component_source === 'template' ? 'template' : `NLP ${pct(l.component_conf)}`}
                  </span>
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </div>
  )
}
