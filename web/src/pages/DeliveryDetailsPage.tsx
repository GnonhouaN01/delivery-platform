import { ArrowLeft } from 'lucide-react'
import { useCallback, useState } from 'react'
import { Link, useLocation, useParams } from 'react-router-dom'
import { useAuth } from '../auth/AuthProvider'
import { Badge, Empty, ErrorState, Loading, useRemote } from '../components/ui'
import { AsyncForm, FormError, PanelHeading, value } from '../components/workflow'
import { action, assignableDrivers, assignableVehicles } from '../api/workflow'
import { dateLabel, labels } from '../api/delivery'
import type { Delivery, History, Proof } from '../api/types'
import { canEditDelivery } from './CreateDeliveryPage'

export function DeliveryDetailsPage() {
  const { id } = useParams()
  const { request } = useAuth()
  const location = useLocation()
  const [localNotice, setNotice] = useState('')
  const initialNotice = (location.state as { confirmation?: string } | null)?.confirmation
  const load = useCallback(async (signal: AbortSignal) => {
    const path = '/deliveries/' + encodeURIComponent(id ?? '')
    return Promise.all([
      request<Delivery>(path, { signal }),
      request<History[]>(path + '/history', { signal }),
      request<Proof[]>(path + '/proofs', { signal }),
    ])
  }, [id, request])
  const { state, retry } = useRemote(load)

  function completed(message: string) {
    setNotice(message)
    retry()
  }

  return <>
    <Link className="back-link" to="/livraisons"><ArrowLeft size={17} /> Retour aux livraisons</Link>
    {(localNotice || initialNotice) && <p role="status" className="form-success page-notice">{localNotice || initialNotice}</p>}
    {state.pending ? <div className="panel"><Loading /></div> : 'error' in state ?
      <div className="panel"><ErrorState error={state.error} retry={retry} /></div> : (() => {
        const [delivery, history, proofs] = state.data
        return <>
          <div className="page-heading"><div><h1>{delivery.reference}</h1><p>Détails de la livraison</p></div>
            <div className="workflow-heading-actions"><Badge status={delivery.status} />
              {canEditDelivery(delivery) && <Link className="button secondary" to={'/livraisons/' + delivery.id + '/modifier'}>Modifier</Link>}
            </div>
          </div>
          <div className="workflow-grid">
            <section className="panel detail-panel"><h2>Informations de livraison</h2>
              <Details rows={[
                ['Client', delivery.customer.nom], ['Téléphone', delivery.customer.telephone || '—'],
                ['Chauffeur', delivery.assignment?.driver.user.nom ?? 'Non affecté'],
                ['Véhicule', delivery.assignment?.vehicle.immatriculation ?? 'Non affecté'],
                ['Date souhaitée', dateLabel(delivery.date_souhaitee)], ['Créée le', dateLabel(delivery.created_at)],
                ['Départ', delivery.pickup_address.libelle + ' · ' + delivery.pickup_address.adresse],
                ['Destination', delivery.destination_address.libelle + ' · ' + delivery.destination_address.adresse],
                ['Consignes', delivery.consignes ?? 'Aucune consigne'],
                ['Affectée le', delivery.assignment?.assigned_at ? dateLabel(delivery.assignment.assigned_at) : '—'],
              ]} />
            </section>
            <DeliveryActions key={delivery.id} delivery={delivery} completed={completed} />
          </div>
          <div className="workflow-grid detail-secondary">
            <section className="panel"><PanelHeading title="Historique des statuts" />
              {history.length ? <ol className="resource-list">{history.map(item => <li key={item.id}>
                <div><Badge status={item.new_status} /><small>{item.old_status ? 'Depuis ' + labels[item.old_status].toLowerCase() : 'Statut initial'}{item.motif && ' · ' + item.motif}</small></div>
                <time dateTime={item.changed_at}>{dateLabel(item.changed_at)}</time></li>)}</ol> : <Empty>Aucun changement de statut.</Empty>}
            </section>
            <section className="panel"><PanelHeading title="Preuves de livraison" />
              {proofs.length ? <ul className="resource-list">{proofs.map(item => <li key={item.id}><div>
                <strong>{({ RECIPIENT_NAME: 'Nom du réceptionnaire', SIGNATURE: 'Signature', PHOTO: 'Photo' } as Record<string, string>)[item.type] ?? item.type}</strong>
                <small>{item.recipient_name || dateLabel(item.created_at)}</small></div></li>)}</ul> : <Empty>Aucune preuve de livraison.</Empty>}
            </section>
          </div>
        </>
      })()}
  </>
}

export function Details({ rows }: { rows: [string, string][] }) {
  return <dl>{rows.map(([label, info]) => <div key={label}><dt>{label}</dt><dd>{info}</dd></div>)}</dl>
}

function DeliveryActions({ delivery, completed }: { delivery: Delivery; completed: (message: string) => void }) {
  const { request } = useAuth()
  const pending = delivery.status === 'EN_ATTENTE'
  const assigned = delivery.status === 'AFFECTEE'
  if (!pending && !assigned) return null
  return <div className="actions-stack">
    {pending && <AssignmentForm delivery={delivery} completed={completed} />}
    {assigned && <section className="panel form-panel">
      <PanelHeading title="Désaffectation" />
      <AsyncForm label="Confirmer la désaffectation" submit={async data => {
        const motif = value(data, 'motif')
        if (motif && motif.length < 3) throw new FormError('Saisissez au moins trois caractères pour le motif.')
        await action(request, delivery.id, 'unassign', motif ? { motif } : undefined)
        completed('Livraison désaffectée.')
      }}>
        <label>Motif de désaffectation (facultatif)<textarea name="motif" maxLength={500} /></label>
      </AsyncForm>
    </section>}
    <section className="panel form-panel">
      <PanelHeading title="Annulation" />
      <AsyncForm label="Confirmer l’annulation" submit={async data => {
        const motif = value(data, 'motif')
        if (motif.length < 3) throw new FormError('Saisissez un motif d’au moins trois caractères.')
        await action(request, delivery.id, 'cancel', { motif })
        completed('Livraison annulée.')
      }}>
        <label>Motif d’annulation<textarea name="motif" minLength={3} maxLength={500} required /></label>
      </AsyncForm>
    </section>
  </div>
}

function AssignmentForm({ delivery, completed }: { delivery: Delivery; completed: (message: string) => void }) {
  const { request } = useAuth()
  const load = useCallback((signal: AbortSignal) => Promise.all([
    assignableDrivers(request, signal), assignableVehicles(request, signal),
  ]), [request])
  const { state, retry } = useRemote(load)
  return <section className="panel form-panel">
    <PanelHeading title="Affectation"><button type="button" className="button secondary" onClick={retry}>Actualiser</button></PanelHeading>
    {state.pending ? <Loading /> : 'error' in state ? <ErrorState error={state.error} retry={retry} /> :
      !state.data[0].length || !state.data[1].length ? <Empty>Affectation indisponible. Un chauffeur et un véhicule disponibles sont nécessaires.</Empty> :
        <AsyncForm label="Affecter la livraison" submit={async data => {
          const driver = state.data[0].find(row => String(row.id) === value(data, 'driver'))
          const vehicle = state.data[1].find(row => String(row.id) === value(data, 'vehicle'))
          if (!driver || !vehicle) throw new FormError('Choisissez un chauffeur et un véhicule disponibles.')
          await action(request, delivery.id, 'assign', { driver_id: driver.id, vehicle_id: vehicle.id })
          completed('Livraison affectée.')
        }}>
          <label>Chauffeur disponible<select name="driver" required><option value="">Choisir un chauffeur</option>
            {state.data[0].map(row => <option key={row.id} value={row.id}>{row.user.nom}</option>)}</select></label>
          <label>Véhicule disponible<select name="vehicle" required><option value="">Choisir un véhicule</option>
            {state.data[1].map(row => <option key={row.id} value={row.id}>{row.immatriculation} · {row.marque} {row.modele}</option>)}</select></label>
        </AsyncForm>}
  </section>
}
