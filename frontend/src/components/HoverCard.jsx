import { ago, COMPONENT_LABELS, pct } from '../api'
import { HealthRing, Sparkline, StatusChip, statusColor } from './bits'

/** The health card shown when hovering a machine on the map. */
export default function HoverCard({ machine: m, history, now }) {
  const h = m.health
  if (!h) {
    return (
      <div className="hc"><div className="hc-head"><div><div className="t">{m.id}</div><div className="s">{m.station_name}</div></div></div>
        <div className="hc-body muted">No health score yet.</div></div>
    )
  }
  const top = h.components?.[0]
  const color = statusColor(h.status)
  const thr = h.alert_threshold ?? 0.5
  const headline =
    h.status === 'DOWN'
      ? `${COMPONENT_LABELS[h.down_component]} failed — out of service`
      : h.degraded_component
        ? `${COMPONENT_LABELS[h.degraded_component]} failed — partial service`
        : top && top.prob >= thr
          ? `${top.label}: ${pct(top.prob)} chance of failure in 7 days`
          : 'No failure expected in the next 7 days'
  return (
    <div className="hc">
      <div className="hc-head">
        <HealthRing score={h.health_score} status={h.status} size={50} />
        <div style={{ flex: 1, minWidth: 0 }}>
          <div className="t">{m.id}</div>
          <div className="s">{m.station_name} · {m.kind}</div>
          <div style={{ marginTop: 4 }}><StatusChip status={h.status} /></div>
        </div>
      </div>
      <div className="hc-body">
        <div className="hc-risk" style={{ borderColor: `${color}55` }}>
          <div className="top"><span style={{ color }}>{headline}</span></div>
          {h.status !== 'DOWN' && top && (
            <div className="muted" style={{ fontSize: 12 }}>
              Highest risk: {top.label} · est. {top.rul_days} days to failure
            </div>
          )}
          {top?.reasons?.[0] && h.status !== 'DOWN' && top.prob >= thr / 2 && (
            <div style={{ fontSize: 12, marginTop: 4 }}>• {top.reasons[0].text}</div>
          )}
        </div>
        <div className="hc-row">
          <span className="k">Health, last 14 days</span>
          <Sparkline points={(history ?? []).map((p) => p.health_score)} color={color} width={130} height={28} />
        </div>
        <div className="hc-row"><span className="k">Failed transactions (24 h)</span><span className="num">{pct(h.txn_fail_rate_24h, 1)}</span></div>
        <div className="hc-row"><span className="k">Anomaly score</span><span className="num">{pct(h.anomaly_score)}</span></div>
        {h.last_issue && (
          <div className="hc-issue">
            <span className={`lvl ${h.last_issue.level}`}>{h.last_issue.level}</span> {h.last_issue.message}
            <div className="faint" style={{ fontSize: 11 }}>{ago(h.last_issue.ts, now)}</div>
          </div>
        )}
      </div>
      <div className="hc-foot"><span>{m.line}</span><span>Click for details</span></div>
    </div>
  )
}
