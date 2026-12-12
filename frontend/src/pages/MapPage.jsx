import { useMemo, useState } from 'react'
import { COMPONENT_COLORS, COMPONENT_LABELS, pct, STATUS, STATUS_ORDER } from '../api'
import { HealthRing, StatusChip } from '../components/bits'
import FleetMap from '../components/FleetMap'
import MachineDrawer from '../components/MachineDrawer'

export default function MapPage({ machines, history, summary, statusFilter, setStatusFilter, selectedId, setSelectedId, now, onTicket, refreshKey, stateId, stateInfo, states }) {
  const [query, setQuery] = useState('')
  const [kind, setKind] = useState('ALL')

  const visible = useMemo(() => {
    const q = query.trim().toLowerCase()
    return machines.filter((m) =>
      (statusFilter === 'ALL' || m.health?.status === statusFilter) &&
      (kind === 'ALL' || m.kind === kind) &&
      (!q || m.id.toLowerCase().includes(q) || m.station_name.toLowerCase().includes(q) || m.line.toLowerCase().includes(q)))
  }, [machines, statusFilter, kind, query])

  const attention = useMemo(
    () => [...visible].sort((a, b) => (a.health?.health_score ?? 101) - (b.health?.health_score ?? 101)),
    [visible],
  )
  const comps = Object.entries(summary?.at_risk_components ?? {})
  const maxComp = Math.max(1, ...comps.map(([, n]) => n))

  return (
    <div className="map-page">
      <div className="map-wrap">
        <FleetMap machines={visible} history={history} selectedId={selectedId} onSelect={setSelectedId} now={now}
          fitKey={stateId} bounds={stateId === 'ALL' ? null : stateInfo?.bounds} allBounds={states?.map((s) => s.bounds)}
          center={stateInfo?.center} />
        {stateInfo && stateInfo.machines === 0 && (
          <div className="map-empty">No TVMs or ATVMs are registered in {stateInfo.name} yet.</div>
        )}
        <div className="map-hint">Hover a machine for its health · click for details · ● ATVM ■ TVM</div>
        <div className="legend">
          {STATUS_ORDER.slice().reverse().map((s) => (
            <span key={s}><span className="dot" style={{ background: STATUS[s].color }} />{STATUS[s].label}</span>
          ))}
        </div>
        {selectedId && (
          <MachineDrawer machineId={selectedId} onClose={() => setSelectedId(null)} onTicket={onTicket} refreshKey={refreshKey} />
        )}
      </div>

      <aside className="side">
        <div className="side-section">
          <div className="side-title">Fleet health · {stateId === 'ALL' ? 'All states' : stateInfo?.name ?? stateId}</div>
          <div className="stat-grid">
            <div className="stat"><div className="v">{summary?.avg_health ?? '—'}</div><div className="l">Average health</div></div>
            <div className="stat"><div className="v">{summary?.machines ?? '—'}</div><div className="l">Machines monitored</div></div>
            <div className="stat"><div className="v" style={{ color: STATUS.AT_RISK.color }}>{(summary?.by_status?.AT_RISK ?? 0) + (summary?.by_status?.WATCH ?? 0)}</div><div className="l">Early warnings</div></div>
            <div className="stat"><div className="v" style={{ color: STATUS.DOWN.color }}>{summary?.by_status?.DOWN ?? 0}</div><div className="l">Down now</div></div>
          </div>
        </div>

        {comps.length > 0 && (
          <div className="side-section">
            <div className="side-title">Components at risk</div>
            {comps.map(([c, n]) => (
              <div className="bar-row" key={c}>
                <span>{COMPONENT_LABELS[c]}</span>
                <div className="bar-track"><div className="bar-fill" style={{ width: `${(n / maxComp) * 100}%`, background: COMPONENT_COLORS[c] }} /></div>
                <span className="num" style={{ textAlign: 'right' }}>{n}</span>
              </div>
            ))}
          </div>
        )}

        <div className="side-section" style={{ display: 'grid', gap: 8 }}>
          <input className="search" placeholder="Search machine, station or line…" value={query} onChange={(e) => setQuery(e.target.value)} aria-label="Search machines" />
          <div className="filters">
            {['ALL', ...STATUS_ORDER].map((s) => (
              <button key={s} className={`chip-btn ${statusFilter === s ? 'on' : ''}`} onClick={() => setStatusFilter(s)}>
                {s === 'ALL' ? 'All' : STATUS[s].label}
              </button>
            ))}
            <span style={{ width: 8 }} />
            {['ALL', 'ATVM', 'TVM'].map((k) => (
              <button key={k} className={`chip-btn ${kind === k ? 'on' : ''}`} onClick={() => setKind(k)}>{k === 'ALL' ? 'Both' : k}</button>
            ))}
          </div>
        </div>

        <div className="side-title" style={{ padding: '12px 16px 4px', margin: 0 }}>Needs attention ({attention.length})</div>
        <div className="attention">
          {attention.map((m) => {
            const h = m.health
            const top = h?.components?.[0]
            return (
              <div key={m.id} className={`att-item ${selectedId === m.id ? 'sel' : ''}`} onClick={() => setSelectedId(m.id)}>
                <HealthRing score={h?.health_score} status={h?.status} size={40} stroke={4} />
                <div style={{ minWidth: 0 }}>
                  <div className="id">{m.id}</div>
                  <div className="meta">
                    {h?.status === 'DOWN' ? `${COMPONENT_LABELS[h.down_component]} failed` :
                      h?.degraded_component ? `${COMPONENT_LABELS[h.degraded_component]} failed (partial)` :
                        top ? `${top.label} ${pct(top.prob)} · ${m.station_name}` : m.station_name}
                  </div>
                </div>
                <StatusChip status={h?.status} />
              </div>
            )
          })}
        </div>
      </aside>
    </div>
  )
}
