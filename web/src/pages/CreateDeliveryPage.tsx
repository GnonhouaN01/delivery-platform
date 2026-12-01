import { useCallback } from 'react'
import { Link, useNavigate, useParams, useSearchParams } from 'react-router-dom'
import { useAuth } from '../auth/AuthProvider'
import { Empty, ErrorState, Loading, useRemote } from '../components/ui'
import { AsyncForm, FormError, PanelHeading, value } from '../components/workflow'
import { activeAddresses, activeCustomers, post } from '../api/workflow'
import type { Delivery } from '../api/types'

export function CreateDeliveryPage() {
  return <DeliveryFormPage />
}

export function EditDeliveryPage() {
  const { id } = useParams()
  const { request } = useAuth()
  const path = '/deliveries/' + encodeURIComponent(id ?? '')
  const load = useCallback((signal: AbortSignal) => request<Delivery>(path, { signal }), [path, request])
  const { state, retry } = useRemote(load)
  if (state.pending) return <Loading />
  if ('error' in state) return <ErrorState error={state.error} retry={retry} />
  if (!canEditDelivery(state.data)) return <Empty>
    Ce statut ne permet plus de modifier la livraison.
    <br /><Link className="back-link" to={'/livraisons/' + state.data.id}>Retour à la livraison</Link>
  </Empty>
  return <DeliveryFormPage key={state.data.id} delivery={state.data} />
}

export function canEditDelivery(delivery: Delivery) {
  return delivery.status === 'EN_ATTENTE' || delivery.status === 'AFFECTEE'
}

function DeliveryFormPage({ delivery }: { delivery?: Delivery }) {
  const { request } = useAuth()
  const [params] = useSearchParams()
  const navigate = useNavigate()
  const load = useCallback((signal: AbortSignal) => Promise.all([
    activeCustomers(request, signal), activeAddresses(request, signal),
  ]), [request])
  const { state, retry } = useRemote(load)

  return <>
    <Link className="back-link" to={delivery ? '/livraisons/' + delivery.id : '/livraisons'}>← {delivery ? 'Retour à la livraison' : 'Retour aux livraisons'}</Link>
    <div className="page-heading"><div><h1>{delivery ? 'Modifier ' + delivery.reference : 'Nouvelle livraison'}</h1><p>Renseignez le client, le trajet et la date souhaitée.</p></div></div>
    <section className="panel form-panel form-wide">
      <PanelHeading title="Informations de livraison" />
      {state.pending ? <Loading /> : 'error' in state ? <ErrorState error={state.error} retry={retry} /> : (() => {
        const [activeCustomerRows, activeAddressRows] = state.data
        const customers: Delivery['customer'][] = [...activeCustomerRows]
        const addresses = [...activeAddressRows]
        if (delivery) {
          if (!customers.some(row => row.id === delivery.customer.id)) customers.push(delivery.customer)
          for (const address of [delivery.pickup_address, delivery.destination_address]) {
            if (!addresses.some(row => row.id === address.id)) addresses.push(address)
          }
        }
        if (!customers.length || addresses.length < 2) return <Empty>
          Préparez un client actif et deux adresses actives distinctes.
          <br /><Link className="back-link" to="/clients">Gérer les clients et adresses</Link>
        </Empty>
        const selected = delivery?.customer.id ?? customers.find(row => String(row.id) === params.get('client'))?.id ?? ''
        const originalDate = delivery ? new Date(delivery.date_souhaitee) : null
        const localDate = originalDate ? new Date(originalDate.getTime() - originalDate.getTimezoneOffset() * 60_000).toISOString().slice(0, 16) : ''
        return <AsyncForm label={delivery ? 'Enregistrer les modifications' : 'Créer la livraison'} submit={async data => {
          const customer = customers.find(row => String(row.id) === value(data, 'client'))
          const pickup = addresses.find(row => String(row.id) === value(data, 'pickup'))
          const destination = addresses.find(row => String(row.id) === value(data, 'destination'))
          const date = new Date(value(data, 'date'))
          if (!customer || !pickup || !destination || !Number.isFinite(date.getTime())) throw new FormError('Complétez les champs obligatoires.')
          if (pickup.id === destination.id) throw new FormError('Le départ et la destination doivent être distincts.')
          const fields = {
            customer_id: customer.id, pickup_address_id: pickup.id, destination_address_id: destination.id,
            date_souhaitee: delivery && value(data, 'date') === localDate ? delivery.date_souhaitee : date.toISOString(),
            consignes: value(data, 'notes') || null,
          }
          const saved = delivery
            ? await post<Delivery>(request, '/deliveries/' + delivery.id, fields, 'PATCH')
            : await post<Delivery>(request, '/deliveries', fields)
          navigate('/livraisons/' + saved.id, { state: { confirmation: delivery ? 'Livraison modifiée.' : 'Livraison créée.' } })
        }}>
          <label>Client<select name="client" defaultValue={selected} required><option value="">Choisir un client</option>
            {customers.map(row => <option key={row.id} value={row.id}>{row.nom}</option>)}</select></label>
          <div className="form-columns">{[['pickup', 'Adresse de départ'], ['destination', 'Adresse de destination']].map(([name, label]) =>
            <label key={name}>{label}<select name={name} defaultValue={name === 'pickup' ? delivery?.pickup_address.id ?? '' : delivery?.destination_address.id ?? ''} required><option value="">Choisir une adresse</option>
              {addresses.map(row => <option key={row.id} value={row.id}>{row.libelle} · {row.adresse}</option>)}</select></label>)}</div>
          <label>Date souhaitée<input name="date" type="datetime-local" defaultValue={localDate} required /><span className="field-note">Fuseau horaire du navigateur.</span></label>
          <label>Consignes (facultatives)<textarea name="notes" defaultValue={delivery?.consignes ?? ''} maxLength={1000} rows={3} /></label>
        </AsyncForm>
      })()}
    </section>
  </>
}
