import L from 'leaflet'
import 'leaflet/dist/leaflet.css'
import { useEffect, useMemo, useRef } from 'react'
import { MapContainer, Marker, TileLayer, Tooltip, useMap } from 'react-leaflet'
import MarkerClusterGroup from 'react-leaflet-cluster'
import { STATUS, STATUS_ORDER } from '../api'
import HoverCard from './HoverCard'

const iconCache = new Map()
function markerIcon(status, kind, selected) {
  const key = `${status}|${kind}|${selected}`
  if (!iconCache.has(key)) {
    const color = STATUS[status]?.color ?? '#64748b'
    iconCache.set(key, L.divIcon({
      className: '',
      iconSize: [22, 22],
      iconAnchor: [11, 11],
      html: `<div class="mk ${status ?? ''} ${kind === 'TVM' ? 'tvm' : ''} ${selected ? 'sel' : ''}">
               <div class="ring" style="border-color:${color}"></div>
               <div class="core" style="background:${color}"></div></div>`,
    }))
  }
  return iconCache.get(key)
}

function clusterIcon(cluster) {
  const statuses = cluster.getAllChildMarkers().map((m) => m.options.status)
  const worst = STATUS_ORDER.find((s) => statuses.includes(s)) ?? 'HEALTHY'
  const bad = statuses.filter((s) => s === 'DOWN' || s === 'AT_RISK').length
  const color = STATUS[worst].color
  return L.divIcon({
    className: '',
    iconSize: [40, 40],
    html: `<div class="cl" style="background:${color}" title="${bad} need attention">${statuses.length}</div>`,
  })
}

function FitAndFly({ machines, selected, fitKey, bounds, allBounds, center }) {
  const map = useMap()
  const fitted = useRef(null)
  useEffect(() => {
    // zoom to the selected state (or all states) whenever the selection changes
    if (fitted.current === fitKey) return
    let b = bounds
    if (!b && center && fitKey !== 'ALL') { map.setView(center, 7); fitted.current = fitKey; return }
    if (!b && allBounds?.length) b = allBounds.filter(Boolean).flat()
    if (!b && machines.length) b = machines.map((m) => [m.location.coordinates[1], m.location.coordinates[0]])
    if (!b) return
    map.fitBounds(L.latLngBounds(b), { padding: [40, 40], maxZoom: 12 })
    fitted.current = fitKey
  }, [fitKey, bounds, allBounds, center, machines, map])
  useEffect(() => {
    if (!selected) return
    const [lon, lat] = selected.location.coordinates
    map.flyTo([lat, lon], Math.max(map.getZoom(), 15), { duration: 0.8 })
  }, [selected?.id]) // eslint-disable-line react-hooks/exhaustive-deps
  return null
}

export default function FleetMap({ machines, history, selectedId, onSelect, now, fitKey, bounds, allBounds, center }) {
  const selected = useMemo(() => machines.find((m) => m.id === selectedId), [machines, selectedId])
  return (
    <MapContainer center={[22.5, 80]} zoom={5} zoomControl preferCanvas={false} minZoom={3} worldCopyJump>
      <TileLayer
        url="https://tile.openstreetmap.org/{z}/{x}/{y}.png"
        attribution='&copy; <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a> contributors'
        maxZoom={19}
        className="dark-tiles"
      />
      <FitAndFly machines={machines} selected={selected} fitKey={fitKey} bounds={bounds} allBounds={allBounds} center={center} />
      <MarkerClusterGroup
        chunkedLoading
        maxClusterRadius={38}
        disableClusteringAtZoom={15}
        showCoverageOnHover={false}
        iconCreateFunction={clusterIcon}
      >
        {machines.map((m) => {
          const status = m.health?.status ?? 'UNKNOWN'
          return (
            <Marker
              key={m.id}
              position={[m.location.coordinates[1], m.location.coordinates[0]]}
              icon={markerIcon(status, m.kind, m.id === selectedId)}
              status={status}
              zIndexOffset={status === 'DOWN' ? 400 : status === 'AT_RISK' ? 300 : 0}
              eventHandlers={{ click: () => onSelect(m.id) }}
            >
              <Tooltip className="hc-tip" direction="auto" offset={[14, 0]} opacity={1}>
                <HoverCard machine={m} history={history?.[m.id]} now={now} />
              </Tooltip>
            </Marker>
          )
        })}
      </MarkerClusterGroup>
    </MapContainer>
  )
}
