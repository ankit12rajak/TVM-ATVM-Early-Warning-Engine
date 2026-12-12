import { COMPONENT_COLORS, COMPONENT_LABELS, STATUS } from '../api'

export function statusColor(status) {
  return STATUS[status]?.color ?? '#64748b'
}

export function StatusChip({ status }) {
  const s = STATUS[status] ?? { label: status ?? 'No data', color: '#64748b' }
  return (
    <span className="chip" style={{ color: s.color, borderColor: `${s.color}66`, background: `${s.color}18` }}>
      <span className="dot" style={{ background: s.color }} />
      {s.label}
    </span>
  )
}

export function CompChip({ component }) {
  return (
    <span className="comp-chip">
      <span className="dot" style={{ background: COMPONENT_COLORS[component] ?? '#64748b', width: 7, height: 7 }} />
      {COMPONENT_LABELS[component] ?? component ?? 'Unknown'}
    </span>
  )
}

export function HealthRing({ score, status, size = 54, stroke = 6 }) {
  const r = (size - stroke) / 2
  const c = 2 * Math.PI * r
  const v = Math.max(0, Math.min(100, score ?? 0))
  const color = statusColor(status)
  return (
    <svg width={size} height={size} style={{ flex: 'none' }} role="img" aria-label={`Health ${v}`}>
      <circle cx={size / 2} cy={size / 2} r={r} stroke="#233145" strokeWidth={stroke} fill="none" />
      <circle
        cx={size / 2} cy={size / 2} r={r} stroke={color} strokeWidth={stroke} fill="none"
        strokeDasharray={`${(v / 100) * c} ${c}`} strokeLinecap="round"
        transform={`rotate(-90 ${size / 2} ${size / 2})`}
      />
      <text x="50%" y="50%" textAnchor="middle" dominantBaseline="central" fill="#e6edf6"
        fontSize={size * 0.3} fontWeight="700">{Math.round(v)}</text>
    </svg>
  )
}

export function Sparkline({ points, width = 120, height = 30, color = '#38bdf8' }) {
  if (!points || points.length < 2) return <span className="faint" style={{ fontSize: 11 }}>no history</span>
  const xs = points.map((_, i) => (i / (points.length - 1)) * (width - 4) + 2)
  const ys = points.map((p) => height - 3 - (Math.max(0, Math.min(100, p)) / 100) * (height - 6))
  const d = xs.map((x, i) => `${i ? 'L' : 'M'}${x.toFixed(1)},${ys[i].toFixed(1)}`).join(' ')
  return (
    <svg width={width} height={height} style={{ display: 'block' }}>
      <line x1="0" x2={width} y1={height - 3 - 0.5 * (height - 6)} y2={height - 3 - 0.5 * (height - 6)} stroke="#2c3d55" strokeDasharray="2 3" />
      <path d={`${d} L${xs.at(-1)},${height} L${xs[0]},${height} Z`} fill={`${color}22`} />
      <path d={d} fill="none" stroke={color} strokeWidth="1.8" strokeLinejoin="round" />
      <circle cx={xs.at(-1)} cy={ys.at(-1)} r="2.6" fill={color} />
    </svg>
  )
}

export function ProbBar({ p, threshold = 0.5, down }) {
  const color = down ? '#ef4444' : p >= threshold ? (p >= 0.8 ? '#ef4444' : '#f97316') : p >= threshold / 2 ? '#eab308' : '#22c55e'
  return (
    <div className="prob">
      <div className="bar-track"><div className="bar-fill" style={{ width: `${Math.max(2, (down ? 1 : p) * 100)}%`, background: color }} /></div>
      <span className="num" style={{ textAlign: 'right', color }}>{down ? 'FAILED' : `${Math.round(p * 100)}%`}</span>
    </div>
  )
}
