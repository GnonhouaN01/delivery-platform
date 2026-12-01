import { ArrowLeft, ChevronLeft, ChevronRight, Search } from 'lucide-react'
import { useCallback } from 'react'
import { Link, useParams, useSearchParams } from 'react-router-dom'
import { dateLabel, deliveryPage, labels, pageSize } from '../api/delivery'
import { statuses, type Delivery } from '../api/types'
import { useAuth } from '../auth/AuthProvider'
import { Badge, DeliveryTable, ErrorState, Loading, useRemote } from '../components/ui'

export function DeliveriesPage() {
  const { request } = useAuth()
  const [params, setParams] = useSearchParams()
  const q = params.get('q') ?? ''
  const requestedStatus = params.get('status')
  const status = statuses.find(item => item === requestedStatus) ?? ''
  const index = Number(params.get('page') ?? 1)
  const page = Number.isSafeInteger(index) && index > 0 && index <= 1_000_000 ? index : 1
  const load = useCallback((signal: AbortSignal) => deliveryPage(request, { q, status, offset: (page - 1) * pageSize }, signal), [request, page, q, status])
  const { state, retry } = useRemote(load)

  function changeSearch(key: string, value: string) {
    setParams(current => {
      const next = new URLSearchParams(current)
      if (value) next.set(key, value)
      else next.delete(key)
      if (key !== 'page') next.delete('page')
      return next
    }, { replace: key !== 'page' })
  }

  return <>
    <div className="page-heading"><div><h1>Livraisons</h1><p>Consultez et filtrez les livraisons de votre flotte.</p></div></div>
    <section className="panel deliveries-list">
      <div className="section-heading"><div><h2>Toutes les livraisons</h2><p>{!state.pending && 'data' in state ? state.data.total + ' livraison(s)' : 'Suivi des missions'}</p></div></div>
      <div className="filters">
        <label className="input-with-icon search"><Search size={18} /><span className="sr-only">Rechercher par référence ou client</span><input value={q} maxLength={100} onChange={event => changeSearch('q', event.target.value)} placeholder="Rechercher par référence ou client…" /></label>
        <label><span className="sr-only">Filtrer par statut</span><select value={status} onChange={event => changeSearch('status', event.target.value)}>
          <option value="">Tous les statuts</option>{statuses.map(item => <option key={item} value={item}>{labels[item]}</option>)}
        </select></label>
      </div>
      {state.pending ? <Loading /> : 'error' in state ? <ErrorState error={state.error} retry={retry} /> : <>
        <DeliveryTable items={state.data.items} />
        <div className="pagination">
          <span>{state.data.items.length ? (state.data.offset + 1) + '–' + (state.data.offset + state.data.items.length) + ' sur ' + state.data.total : '0 résultat sur cette page'}</span>
          <div>
            <button className="button secondary" aria-label="Page précédente" disabled={page === 1} onClick={() => changeSearch('page', String(page - 1))}><ChevronLeft size={17} /></button>
            <span aria-current="page">Page {page}</span>
            <button className="button secondary" aria-label="Page suivante" disabled={state.data.offset + state.data.limit >= state.data.total} onClick={() => changeSearch('page', String(page + 1))}><ChevronRight size={17} /></button>
          </div>
        </div>
      </>}
    </section>
  </>
}

export function DeliveryDetailsPage() {
  const { id } = useParams()
  const { request } = useAuth()
  const load = useCallback((signal: AbortSignal) => request<Delivery>('/deliveries/' + encodeURIComponent(id ?? ''), { signal }), [id, request])
  const { state, retry } = useRemote(load)
  return <>
    <Link className="back-link" to="/livraisons"><ArrowLeft size={17} /> Retour aux livraisons</Link>
    {state.pending ? <div className="panel"><Loading /></div> : 'error' in state ? <div className="panel"><ErrorState error={state.error} retry={retry} /></div> : <DeliveryDetails delivery={state.data} />}
  </>
}

function DeliveryDetails({ delivery }: { delivery: Delivery }) {
  return <>
    <div className="page-heading"><div><h1>{delivery.reference}</h1><p>Détails de la livraison</p></div><Badge status={delivery.status} /></div>
    <section className="panel detail-panel"><h2>Informations de livraison</h2>
      <dl>{[
        ['Client', delivery.customer.nom],
        ['Chauffeur', delivery.assignment?.driver.user.nom ?? 'Non affecté'],
        ['Véhicule', delivery.assignment?.vehicle.immatriculation ?? 'Non affecté'],
        ['Date souhaitée', dateLabel(delivery.date_souhaitee)],
        ['Départ', delivery.pickup_address.libelle + ' · ' + delivery.pickup_address.adresse],
        ['Destination', delivery.destination_address.libelle + ' · ' + delivery.destination_address.adresse],
        ['Consignes', delivery.consignes ?? 'Aucune consigne'],
      ].map(([label, value]) => <div key={label}><dt>{label}</dt><dd>{value}</dd></div>)}</dl>
    </section>
  </>
}
