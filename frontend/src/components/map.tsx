import 'leaflet/dist/leaflet.css'

import L from 'leaflet'
import { useEffect, useMemo } from 'react'
import { MapContainer, Marker, TileLayer, Tooltip, useMap, useMapEvents } from 'react-leaflet'

import { cn } from '@/lib/utils'
import { useThemeStore } from '@/stores/theme'

export interface MapPoint {
  id: string
  lat: number
  lng: number
  label: string
  highlighted?: boolean
  kind?: 'price' | 'pin' | 'user' | 'landmark'
  title?: string
}

function icon(p: MapPoint) {
  if (p.kind === 'user') {
    return L.divIcon({
      className: '',
      html: '<span style="display:block;width:16px;height:16px;border-radius:9999px;background:#2563eb;border:3px solid white;box-shadow:0 0 0 6px rgba(37,99,235,.25)"></span>',
      iconSize: [16, 16],
    })
  }
  if (p.kind === 'landmark') {
    return L.divIcon({
      className: '',
      html: `<span style="display:block;width:10px;height:10px;border-radius:9999px;background:#d97706;border:2px solid white"></span>`,
      iconSize: [10, 10],
    })
  }
  const active = p.highlighted
  return L.divIcon({
    className: '',
    html: `<span style="display:inline-block;transform:translate(-50%,-100%);white-space:nowrap;padding:4px 8px;border-radius:9999px;font:700 12px 'Plus Jakarta Sans',sans-serif;background:${active ? '#0f766e' : 'white'};color:${active ? 'white' : '#0f172a'};box-shadow:0 2px 8px rgba(0,0,0,.25);border:1px solid rgba(15,23,42,.1)">${p.label}</span>`,
    iconSize: [0, 0],
  })
}

function FitBounds({ points }: { points: MapPoint[] }) {
  const map = useMap()
  useEffect(() => {
    if (!points.length) return
    if (points.length === 1) {
      map.setView([points[0]!.lat, points[0]!.lng], 14)
      return
    }
    map.fitBounds(L.latLngBounds(points.map((p) => [p.lat, p.lng])), {
      padding: [40, 40],
      maxZoom: 15,
    })
  }, [map, points])
  return null
}

// Leaflet measures its container once; if that happens while hidden (display:none in List view)
// it renders tiles for a 0x0 map. Re-measure whenever the container actually changes size.
function AutoResize() {
  const map = useMap()
  useEffect(() => {
    const observer = new ResizeObserver(() => map.invalidateSize())
    observer.observe(map.getContainer())
    return () => observer.disconnect()
  }, [map])
  return null
}

function MoveListener({ onMove }: { onMove?: (c: { lat: number; lng: number }) => void }) {
  useMapEvents({
    dragend(e) {
      const c = e.target.getCenter()
      onMove?.({ lat: c.lat, lng: c.lng })
    },
  })
  return null
}

function ClickPicker({ onPick }: { onPick?: (c: { lat: number; lng: number }) => void }) {
  useMapEvents({
    click(e) {
      onPick?.({ lat: e.latlng.lat, lng: e.latlng.lng })
    },
  })
  return null
}

export function HotelMap({
  points,
  onSelect,
  onMove,
  onPick,
  className,
  fit = true,
}: {
  points: MapPoint[]
  onSelect?: (id: string) => void
  onMove?: (c: { lat: number; lng: number }) => void
  onPick?: (c: { lat: number; lng: number }) => void
  className?: string
  fit?: boolean
}) {
  const pref = useThemeStore((s) => s.preference)
  const dark =
    pref === 'dark' ||
    (pref === 'system' && window.matchMedia?.('(prefers-color-scheme: dark)').matches)
  const fitPoints = useMemo(() => points.filter((p) => p.kind !== 'landmark'), [points])
  const center: [number, number] = points[0] ? [points[0].lat, points[0].lng] : [22.5, 79]

  return (
    <MapContainer
      center={center}
      zoom={points.length ? 12 : 4}
      scrollWheelZoom
      className={cn(dark && 'aurevia-map-dark', className)}
      style={{ background: dark ? '#09201D' : '#e2e8f0' }}
    >
      <TileLayer
        attribution='&copy; <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a> contributors'
        maxZoom={19}
        url="https://tile.openstreetmap.org/{z}/{x}/{y}.png"
      />
      <AutoResize />
      {fit ? <FitBounds points={fitPoints} /> : null}
      <MoveListener onMove={onMove} />
      <ClickPicker onPick={onPick} />
      {points.map((p) => (
        <Marker
          key={p.id}
          position={[p.lat, p.lng]}
          icon={icon(p)}
          zIndexOffset={p.highlighted ? 1000 : 0}
          eventHandlers={{ click: () => onSelect?.(p.id) }}
        >
          {p.title ? <Tooltip direction="top">{p.title}</Tooltip> : null}
        </Marker>
      ))}
    </MapContainer>
  )
}
