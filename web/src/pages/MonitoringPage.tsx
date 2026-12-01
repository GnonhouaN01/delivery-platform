import { useCallback, useEffect, useMemo, useRef, useState } from 'react'
import { Link } from 'react-router-dom'
import { useAuth } from '../auth/AuthProvider'
import { useRealtime } from '../auth/RealtimeProvider'
import { isStale, timedPosition } from '../api/realtime'
import type { FleetPosition, FleetSnapshot } from '../api/supervision'
import type { Delivery } from '../api/types'
import { catalog } from '../api/workflow'
import { FleetMap } from '../components/FleetMap'
import { formatTime, useInterval } from '../components/supervision'
import { Empty, ErrorState, Loading } from '../components/ui'
import { PanelHeading } from '../components/workflow'

export function MonitoringPage() {
  const { request, demo } = useAuth()
  const { fleet, staleAfter, connection, missionRevision } = useRealtime()
  const [selected, setSelected] = useState<FleetPosition | null>(null)
  const [expiryTick, expire] = useState(0)
  const [data, setData] = useState<{ snapshot: FleetSnapshot; missions: Delivery[]; fetched: number }>()
  const [error, setError] = useState<unknown>()
  const inFlight = useRef<AbortController | null>(null)

  const refresh = useCallback(() => {
    if (inFlight.current) return
    const controller = new AbortController()
    inFlight.current = controller
    const signal = controller.signal
    const snapshot = demo
      ? Promise.resolve<FleetSnapshot>({ generated_at: new Date().toISOString(), stale_after_seconds: 0, items: [] })
      : request<FleetSnapshot>('/fleet/locations?include_stale=true&limit=500', { signal })
    void Promise.all([snapshot, catalog<Delivery>(request, '/deliveries', { status: 'EN_COURS' }, signal)])
      .then(([snapshot, missions]) => {
        if (signal.aborted) return
        const fetched = Date.now()
        setData({ snapshot, missions, fetched })
        setError(undefined)
      }).catch(cause => { if (!signal.aborted) setError(cause) })
      .finally(() => { if (inFlight.current === controller) inFlight.current = null })
  }, [demo, request])
  useEffect(() => () => {
    inFlight.current?.abort()
    inFlight.current = null
  }, [refresh])
  useEffect(() => {
    inFlight.current?.abort()
    inFlight.current = null
    refresh()
  }, [refresh, missionRevision])
  useInterval(refresh, demo ? null : 30_000)
  const { rows, mapPositions, nextExpiry } = useMemo(() => {
    const now = Date.now()
    const limit = data?.snapshot.stale_after_seconds ?? staleAfter ?? 0
    let soonest: number | undefined
    const latest = new Map(data?.snapshot.items.map(item => [item.driver_id, timedPosition(item, data.fetched)]))
    for (const [driver, entry] of fleet) {
      const old = latest.get(driver)
      if (!old || Date.parse(entry.position.recorded_at) > Date.parse(old.position.recorded_at)) latest.set(driver, entry)
    }
    const rows = (data?.missions || []).map(delivery => {
      const point = delivery.assignment?.driver.id
      const latestForDriver = point === undefined ? undefined : latest.get(point)
      const entry = latestForDriver?.position.delivery_id === delivery.id ? latestForDriver : undefined
      const stale = entry ? isStale(entry, limit, now) : false
      if (entry && !stale) {
        const expiry = entry.measuredAt + (limit + 1) * 1_000
        if (!soonest || expiry < soonest) soonest = expiry
      }
      return { delivery, position: entry?.position, stale }
    })
    return { rows, mapPositions: rows.flatMap(({ position, stale }) => position ? [{ position, stale }] : []), nextExpiry: soonest }
  }, [data, fleet, expiryTick, staleAfter])
  useEffect(() => {
    if (nextExpiry === undefined) return
    const timer = setTimeout(() => expire(tick => tick + 1), Math.max(0, nextExpiry - Date.now()))
    return () => clearTimeout(timer)
  }, [nextExpiry, expiryTick])
  const status = demo ? 'Démonstration · aucune position simulée' : {
    connecting: 'Connexion au direct…', live: 'Direct connecté',
    offline: 'Direct indisponible · actualisation périodique', denied: 'Accès au direct refusé · actualisation périodique',
  }[connection]

  return <>
    <div className="page-heading"><div><h1>Suivi en direct</h1><p>Dernières positions des missions en cours.</p></div>
      <div className="workflow-heading-actions"><span className={'badge ' + (!demo && connection === 'live' ? 'status-livree' : 'status-en_attente')} role="status">{status}</span>
        <button type="button" className="button secondary" onClick={refresh}>Actualiser</button></div>
    </div>
    {error !== undefined && <div className="panel"><ErrorState error={error} retry={refresh} /></div>}
    <div className="workflow-grid supervision-grid">
      <section className="panel"><PanelHeading title="Carte de la flotte" />
        <FleetMap positions={mapPositions} selected={selected} />
      </section>
      <section className="panel"><PanelHeading title="Missions en cours" />
        {!data && error === undefined ? <Loading /> : data && (rows.length
          ? <ul className="resource-list">{rows.map(({ delivery, position, stale }) =>
            <li key={delivery.id}><div>
              <Link className="reference" to={'/livraisons/' + delivery.id}>{delivery.reference}</Link>
              <small>{position?.driver_nom ?? delivery.assignment?.driver.user.nom ?? 'Chauffeur non renseigné'}
                {delivery.assignment?.vehicle.immatriculation && ' · ' + delivery.assignment.vehicle.immatriculation}</small>
              {position
                ? <small><time dateTime={position.recorded_at}>{formatTime(position.recorded_at)}</time> · {position.latitude.toFixed(5)}, {position.longitude.toFixed(5)}</small>
                : <small>Aucune position reçue.</small>}
            </div>
              {position && <><span className={'badge ' + (stale ? 'status-en_attente' : 'status-livree')}>{stale ? 'Position ancienne' : 'Position récente'}</span>
                <button type="button" className="button secondary" aria-label={'Centrer ' + delivery.reference}
                  onClick={() => setSelected({ ...position })}>Centrer</button></>}
            </li>)}</ul>
          : <Empty>Aucune mission en cours.</Empty>)}
      </section>
    </div>
  </>
}
