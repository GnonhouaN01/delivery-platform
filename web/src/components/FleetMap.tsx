import { useEffect, useRef } from 'react'
import { circleMarker, latLngBounds, layerGroup, map, tileLayer, type LayerGroup, type Map } from 'leaflet'
import 'leaflet/dist/leaflet.css'
import type { FleetPosition } from '../api/supervision'

export interface MapPosition {
  position: FleetPosition
  stale: boolean
}

export function FleetMap({ positions, selected }: { positions: MapPosition[]; selected: { driver: number } | null }) {
  const element = useRef<HTMLDivElement>(null)
  const instance = useRef<Map | null>(null)
  const markers = useRef<LayerGroup | null>(null)
  const fitted = useRef(false)
  const tileUrl = import.meta.env.VITE_FLEET_TILE_URL?.trim()
  useEffect(() => {
    const view = map(element.current!, {
      scrollWheelZoom: false, zoomAnimation: false, fadeAnimation: false, markerZoomAnimation: false,
    }).setView([0, 0], 2)
    instance.current = view
    markers.current = layerGroup().addTo(view)
    if (tileUrl) {
      const attribution = document.createElement('span')
      attribution.textContent = import.meta.env.VITE_FLEET_TILE_ATTRIBUTION || ''
      tileLayer(tileUrl, { attribution: attribution.innerHTML, referrerPolicy: 'no-referrer' }).addTo(view)
    }
    const resize = typeof ResizeObserver === 'undefined' ? null : new ResizeObserver(() => view.invalidateSize())
    resize?.observe(element.current!)
    return () => {
      resize?.disconnect()
      instance.current = null
      markers.current = null
      view.remove()
      fitted.current = false
    }
  }, [tileUrl])

  useEffect(() => {
    const view = instance.current
    const group = markers.current
    if (!view || !group) return
    group.clearLayers()
    for (const { position, stale } of positions) {
      const label = document.createElement('span')
      label.textContent = position.delivery_reference + ' · ' + position.driver_nom + (stale ? ' · Position ancienne' : '')
      circleMarker([position.latitude, position.longitude], {
        radius: 8, color: '#fff', weight: 2, fillColor: stale ? '#a36516' : '#315ff5', fillOpacity: 1,
      }).bindTooltip(label).addTo(group)
    }
    if (!fitted.current && positions.length) {
      fitted.current = true
      view.fitBounds(latLngBounds(positions.map(({ position: row }) => [row.latitude, row.longitude])),
        { padding: [35, 35], maxZoom: 14, animate: false })
    }
  }, [positions])

  useEffect(() => {
    const match = positions.find(({ position }) => position.driver_id === selected?.driver)
    if (match && instance.current) {
      const { latitude, longitude } = match.position
      instance.current.setView([latitude, longitude], Math.max(12, instance.current.getZoom()), { animate: false })
    }
  // Une sélection centre la carte une fois et laisse ensuite l’utilisateur la déplacer.
  // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [selected])

  return <>
    <div ref={element} className="fleet-map" role="region" aria-label="Carte des positions de la flotte" />
    {!tileUrl && <p className="map-note">Fond cartographique non configuré. Les marqueurs utilisent les coordonnées GPS.</p>}
  </>
}
