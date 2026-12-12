import { useEffect, useState } from 'react'
import { api } from '../api'
import { CompChip } from '../components/bits'

const STAGE = {
  baseline: ['Normal noise', '#8a9bb3'],
  precursor: ['Early warning sign', '#eab308'],
  late: ['Late warning sign', '#f97316'],
  failure: ['Failure', '#ef4444'],
}

export default function CodesPage() {
  const [cat, setCat] = useState(null)
  const [templates, setTemplates] = useState([])
  useEffect(() => {
    api.get('/catalog').then(setCat)
    api.get('/nlp/templates').then(setTemplates).catch(() => setTemplates([]))
  }, [])
  if (!cat) return <div className="page muted">Loading…</div>
  return (
    <div className="page">
      <h2>Error-code library</h2>
      <div className="sub">What each code means, whether it is an early warning sign, and what to do about each component.</div>
      <div className="panel" style={{ marginBottom: 20 }}>
        <table className="table">
          <thead><tr><th>Component</th><th>Recommended action</th><th>Spare to carry</th></tr></thead>
          <tbody>{cat.components.map((c) => (
            <tr key={c.id}><td><CompChip component={c.id} /></td><td>{c.action}</td><td className="muted">{c.spare}</td></tr>
          ))}</tbody>
        </table>
      </div>
      <div className="panel" style={{ marginBottom: 20 }}>
        <table className="table">
          <thead><tr><th>Code</th><th>Component</th><th>Severity</th><th>Role in early warning</th><th>Example messages</th></tr></thead>
          <tbody>{cat.codes.map((c) => (
            <tr key={c.code}>
              <td className="mono">{c.code}</td>
              <td><CompChip component={c.component} /></td>
              <td><span className={`lvl ${c.severity}`}>{c.severity}</span></td>
              <td style={{ color: STAGE[c.stage][1] }}>{STAGE[c.stage][0]}</td>
              <td className="muted">{c.examples.map((e) => e.replace(/\{\w+\}/g, '…')).join(' · ')}</td>
            </tr>
          ))}</tbody>
        </table>
      </div>
      <h2 style={{ fontSize: 15 }}>Message templates learned by the NLP ({templates.length})</h2>
      <div className="sub">Drain3 groups raw log lines into templates; each template is linked to a component.</div>
      <div className="panel">
        <table className="table">
          <thead><tr><th>ID</th><th>Template</th><th>Component</th><th>Lines</th><th>Machines</th></tr></thead>
          <tbody>{templates.map((t) => (
            <tr key={t.template_id}>
              <td className="mono faint">{t.template_id}</td><td className="mono">{t.template}</td>
              <td><CompChip component={t.component} /></td><td className="num">{t.count}</td><td className="num">{t.machines}</td>
            </tr>
          ))}</tbody>
        </table>
      </div>
    </div>
  )
}
