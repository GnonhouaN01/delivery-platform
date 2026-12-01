import { useEffect, useMemo, useRef, useState } from 'react'
import { circleMarker, latLngBounds, layerGroup, map, tileLayer, type LayerGroup, type Map, type TileLayer } from 'leaflet'
import 'leaflet/dist/leaflet.css'
import type { FleetPosition } from '../api/supervision'
import { tileAttribution, tileConfiguration } from '../api/tiles'

export interface MapPosition {
  position: FleetPosition
  stale: boolean
}

export function FleetMap({ positions, selected }: { positions: MapPosition[]; selected: FleetPosition | null }) {
  const element = useRef<HTMLDivElement>(null)
  const instance = useRef<Map | null>(null)
  const markers = useRef<LayerGroup | null>(null)
  const tiles = useRef<TileLayer | null>(null)
  const fitted = useRef(false)
  const [tileError, setTileError] = useState(false)
  const config = useMemo(() => tileConfiguration(import.meta.env.VITE_FLEET_TILE_URL,
    import.meta.env.VITE_FLEET_TILE_ATTRIBUTION, import.meta.env.VITE_FLEET_TILE_ATTRIBUTION_URL), [])

  function fitPositions(view: Map, rows: MapPosition[]) {
    view.fitBounds(latLngBounds(rows.map(({ position }) => [position.latitude, position.longitude])),
      { padding: [35, 35], maxZoom: 14, animate: false })
  }

  useEffect(() => {
    const view = map(element.current!, {
      scrollWheelZoom: false, zoomAnimation: false, fadeAnimation: false, markerZoomAnimation: false,
    }).setView([0, 0], 2)
    instance.current = view
    markers.current = layerGroup().addTo(view)
    if (config.state === 'configured') {
      let failedBatch = false
      tiles.current = tileLayer(config.tiles.url, {
        attribution: tileAttribution(config.tiles), referrerPolicy: 'no-referrer',
      }).on('loading', () => { failedBatch = false })
        .on('tileerror', () => { failedBatch = true; setTileError(true) })
        .on('load', () => setTileError(failedBatch))
        .addTo(view)
    }
    const zoom = view.zoomControl
    zoom.getContainer()?.querySelector('.leaflet-control-zoom-in')?.setAttribute('aria-label', 'Zoom avant')
    zoom.getContainer()?.querySelector('.leaflet-control-zoom-out')?.setAttribute('aria-label', 'Zoom arrière')
    const resize = typeof ResizeObserver === 'undefined' ? null : new ResizeObserver(() => view.invalidateSize())
    resize?.observe(element.current!)
    return () => {
      resize?.disconnect()
      tiles.current?.off()
      tiles.current = null
      instance.current = null
      markers.current = null
      view.remove()
      fitted.current = false
    }
  }, [config])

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
      fitPositions(view, positions)
    }
  }, [positions])

  useEffect(() => {
    if (selected && instance.current) {
      const { latitude, longitude } = selected
      instance.current.setView([latitude, longitude], Math.max(12, instance.current.getZoom()), { animate: false })
    }
  }, [selected])

  return <>
    <div ref={element} className="fleet-map" role="region" aria-label="Carte des positions de la flotte" />
    <div className="map-tools">
      <ul className="map-key" aria-label="Légende des positions">
        <li><i /> Récente</li><li><i /> Ancienne</li><li>Sans position · aucun marqueur</li>
      </ul>
      {!!positions.length && <button type="button" className="button secondary" onClick={() => {
        if (instance.current) fitPositions(instance.current, positions)
      }}>Voir toutes les positions</button>}
    </div>
    {config.state === 'missing' && <p className="map-note">Fond cartographique non configuré. Les marqueurs utilisent les coordonnées GPS.</p>}
    {config.state === 'invalid' && <p className="map-note" role="status">Configuration du fond cartographique invalide. Les positions GPS restent consultables.</p>}
    {tileError && <div className="map-note tile-feedback" role="status">
      <span>Les tuiles du fournisseur sont indisponibles. Les positions GPS restent consultables.</span>
      <button type="button" className="button secondary" onClick={() => tiles.current?.redraw()}>Recharger le fond</button>
    </div>}
  </>
}
