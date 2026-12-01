import { useCallback } from 'react'
import { Link } from 'react-router-dom'
import { useAuth } from '../auth/AuthProvider'
import { Empty, ErrorState, Loading, useRemote } from '../components/ui'
import { PanelHeading } from '../components/workflow'
import { assignableDrivers, assignableVehicles } from '../api/workflow'

export function ResourcesPage({ kind }: { kind: 'drivers' | 'vehicles' }) {
  const { request } = useAuth()
  const drivers = kind === 'drivers'
  const title = drivers ? 'Chauffeurs' : 'Véhicules'
  const load = useCallback(async (signal: AbortSignal) => drivers
    ? (await assignableDrivers(request, signal)).map(row => ({ id: row.id, label: row.user.nom, detail: row.telephone }))
    : (await assignableVehicles(request, signal)).map(row => ({ id: row.id, label: row.immatriculation, detail: row.marque + ' ' + row.modele + ' · ' + row.capacity_kg + ' kg' })),
  [request, drivers])
  const { state, retry } = useRemote(load)

  return <>
    <div className="page-heading"><div><h1>{title}</h1><p>Ressources disponibles pour une nouvelle affectation.</p></div>
      <Link to="/affectations" className="button secondary">Voir les affectations</Link></div>
    <section className="panel"><PanelHeading title={title + ' disponibles'}><button className="button secondary" onClick={retry}>Actualiser</button></PanelHeading>
      {state.pending ? <Loading /> : 'error' in state ? <ErrorState error={state.error} retry={retry} /> :
        state.data.length ? <ul className="resource-list">{state.data.map(row => <li key={row.id}>
          <div><strong>{row.label}</strong><small>{row.detail}</small></div><span className="badge status-livree"><i />Disponible</span>
        </li>)}</ul> : <Empty>Aucune ressource disponible.</Empty>}
    </section>
  </>
}
