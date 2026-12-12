import { RefreshCw } from 'lucide-react'
import { useEffect, useState } from 'react'
import { Bar, BarChart, ResponsiveContainer, Tooltip, XAxis, YAxis } from 'recharts'
import { api, COMPONENT_LABELS, fmtTime, pct } from '../api'

function Metric({ v, l, hint }) {
  return <div className="stat" title={hint}><div className="v">{v}</div><div className="l">{l}</div></div>
}

export default function ModelsPage() {
  const [m, setM] = useState(null)
  const [busy, setBusy] = useState(false)
  const [msg, setMsg] = useState(null)
  const load = () => api.get('/models/metrics').then(setM)
  useEffect(() => { load() }, [])

  const retrain = async () => {
    setBusy(true); setMsg(null)
    try {
      const r = await api.post('/models/retrain', {})
      setMsg(`Retrained in ${r.train_seconds}s`)
      load()
    } catch (e) { setMsg(e.message) } finally { setBusy(false) }
  }

  if (!m) return <div className="page muted">Loading…</div>
  const f = m.failure_model ?? {}
  const total = Object.values(m.feature_importance ?? {}).reduce((a, b) => a + b, 0) || 1
  const imp = Object.entries(m.feature_importance ?? {}).map(([k, v]) => ({ k, v: +((v / total) * 100).toFixed(1) }))
  return (
    <div className="page">
      <div style={{ display: 'flex', alignItems: 'center', gap: 12 }}>
        <div style={{ flex: 1 }}>
          <h2>AI models</h2>
          <div className="sub">Trained {fmtTime(m.trained_at)} on data up to {fmtTime(m.data_now)}. Scores are measured on the most recent 21 days, which the model did not train on.</div>
        </div>
        {msg && <span className="muted">{msg}</span>}
        <button className="btn" onClick={retrain} disabled={busy}><RefreshCw size={15} className={busy ? 'spin' : ''} /> {busy ? 'Retraining…' : 'Retrain now'}</button>
      </div>

      <h3 className="side-title" style={{ marginTop: 10 }}>Failure prediction — LightGBM, 7-day horizon</h3>
      <div className="grid-4" style={{ marginBottom: 20 }}>
        <Metric v={pct(f.failure_catch_rate)} l={`Failures warned in advance (${f.failures_warned}/${f.failures_in_test})`} />
        <Metric v={`${f.median_lead_days ?? '—'} d`} l="Median warning lead time" />
        <Metric v={pct(f.precision)} l="Precision (alerts that were real)" />
        <Metric v={f.roc_auc?.toFixed(3)} l="ROC-AUC" />
      </div>

      <div className="grid-2" style={{ marginBottom: 20 }}>
        <div className="card">
          <h3>What the model looks at most</h3>
          <ResponsiveContainer width="100%" height={260}>
            <BarChart data={imp} layout="vertical" margin={{ left: 40 }}>
              <XAxis type="number" hide />
              <YAxis type="category" dataKey="k" stroke="#8a9bb3" fontSize={11} width={120} tickLine={false} />
              <Tooltip contentStyle={{ background: '#1c2737', border: '1px solid #2c3d55', fontSize: 12 }} />
              <Bar dataKey="v" name="share of importance %" fill="#38bdf8" radius={[0, 3, 3, 0]} label={{ position: 'right', fill: '#8a9bb3', fontSize: 11, formatter: (v) => `${v}%` }} />
            </BarChart>
          </ResponsiveContainer>
        </div>
        <div className="card">
          <h3>Model stack</h3>
          <table className="comp-table">
            <tbody>
              <tr><td><b>NLP templates</b></td><td>Drain3: {m.nlp?.templates_total} templates, code purity {pct(m.nlp?.template_code_purity)}</td></tr>
              <tr><td><b>NLP classifier</b></td><td>{m.nlp?.embedder} + logistic regression: {pct(m.nlp?.unseen_template_accuracy)} on unseen templates</td></tr>
              <tr><td><b>Failure model</b></td><td>LightGBM on {f.train_rows?.toLocaleString()} snapshots, alert threshold {f.threshold}</td></tr>
              <tr><td><b>Anomaly</b></td><td>Isolation Forest (machine-level) + DeepLog LSTM over {m.deeplog?.vocab} templates</td></tr>
              <tr><td><b>Remaining life</b></td><td>Weibull per component (lifelines), combined with the 7-day probability</td></tr>
              <tr><td><b>Explanations</b></td><td>SHAP contributions from LightGBM</td></tr>
            </tbody>
          </table>
        </div>
      </div>

      <div className="card">
        <h3>Weibull life model per component</h3>
        <table className="comp-table">
          <thead><tr><th>Component</th><th>Characteristic life (days)</th><th>Shape (&gt;1 = wears out)</th></tr></thead>
          <tbody>
            {Object.entries(m.life_model ?? {}).map(([c, v]) => (
              <tr key={c}><td>{COMPONENT_LABELS[c]}</td><td className="num">{v.scale_days}</td><td className="num">{v.shape}</td></tr>
            ))}
          </tbody>
        </table>
      </div>
    </div>
  )
}
