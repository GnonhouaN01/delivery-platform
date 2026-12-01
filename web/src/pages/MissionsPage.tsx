import { useCallback, useState } from 'react'
import { Link, useParams } from 'react-router-dom'
import type { Mission, Page, Proof } from '../api/types'
import { useAuth } from '../auth/AuthProvider'
import { Badge, Empty, ErrorState, Loading, useRemote } from '../components/ui'
import { AsyncForm, FormError, Pagination, PanelHeading, value } from '../components/workflow'
import { dateLabel } from '../api/delivery'
import { pagePath, post } from '../api/workflow'
import { Details } from './DeliveryDetailsPage'

export function MissionsPage() {
  const { request } = useAuth()
  const [offset, setOffset] = useState(0)
  const load = useCallback((signal: AbortSignal) => request<Page<Mission>>(pagePath('/missions', {}, offset), { signal }), [request, offset])
  const { state, retry } = useRemote(load)
  return <>
    <div className="page-heading"><div><h1>Mes missions</h1><p>Consultez vos missions et leur état.</p></div></div>
    <section className="panel"><PanelHeading title="Missions attribuées" />
      {state.pending ? <Loading /> : 'error' in state ? <ErrorState error={state.error} retry={retry} /> : <>
        {state.data.items.length ? <ul className="resource-list">{state.data.items.map(row => <li key={row.id}>
          <div><Link className="reference" to={'/missions/' + row.id}>{row.reference}</Link>
            <small>{row.customer.nom} · {dateLabel(row.date_souhaitee)}</small></div><Badge status={row.status} />
        </li>)}</ul> : <Empty>Aucune mission à afficher.</Empty>}
        <Pagination page={state.data} onOffset={setOffset} />
      </>}
    </section>
  </>
}

export function MissionPage() {
  const { id } = useParams()
  const { request } = useAuth()
  const [notice, setNotice] = useState('')
  const path = '/missions/' + encodeURIComponent(id ?? '')
  const load = useCallback((signal: AbortSignal) => Promise.all([
    request<Mission>(path, { signal }), request<Proof[]>(path + '/proofs', { signal }),
  ]), [request, path])
  const { state, retry } = useRemote(load)

  function done(message: string) { setNotice(message); retry() }

  return <>
    <Link className="back-link" to="/missions">← Retour à mes missions</Link>
    {notice && <p className="form-success page-notice" role="status">{notice}</p>}
    {state.pending ? <div className="panel"><Loading /></div> : 'error' in state ?
      <div className="panel"><ErrorState error={state.error} retry={retry} /></div> : (() => {
        const [mission, proofs] = state.data
        return <>
          <div className="page-heading"><div><h1>{mission.reference}</h1><p>Détail de la mission</p></div><Badge status={mission.status} /></div>
          <div className="workflow-grid">
            <section className="panel detail-panel"><h2>Trajet et client</h2><Details rows={[
              ['Client', mission.customer.nom], ['Téléphone', mission.customer.telephone],
              ['Départ', mission.pickup_address.adresse], ['Destination', mission.destination_address.adresse],
              ['Véhicule', mission.vehicle.immatriculation], ['Date souhaitée', dateLabel(mission.date_souhaitee)],
              ['Consignes', mission.consignes ?? 'Aucune consigne'],
            ]} /></section>
            <div className="actions-stack">
              {mission.status === 'AFFECTEE' && <section className="panel form-panel"><PanelHeading title="Démarrage" />
                <AsyncForm label="Confirmer le démarrage" submit={async () => {
                  await post<Mission>(request, path + '/start')
                  done('Mission démarrée.')
                }}><p className="field-note">Le statut passera à « En cours ».</p></AsyncForm>
              </section>}
              {mission.status === 'EN_COURS' && <>
                <section className="panel form-panel"><PanelHeading title="Preuve de réception" />
                  <AsyncForm label="Enregistrer la preuve" submit={async data => {
                    const name = value(data, 'recipient')
                    if (name.length < 2) throw new FormError('Le nom doit contenir au moins deux caractères.')
                    await post<Proof>(request, path + '/proofs', { type: 'RECIPIENT_NAME', recipient_name: name })
                    done('Preuve enregistrée.')
                  }}>
                    <label>Nom du réceptionnaire<input name="recipient" minLength={2} maxLength={150} required /></label>
                  </AsyncForm>
                </section>
                <section className="panel form-panel"><PanelHeading title="Clôture" />
                  <AsyncForm label="Confirmer la livraison" submit={async () => {
                    await post<Mission>(request, path + '/complete')
                    done('Mission livrée.')
                  }}><p className="field-note">Enregistrez la preuve de réception si elle est requise.</p></AsyncForm>
                  <AsyncForm label="Confirmer l’échec" submit={async data => {
                    const motif = value(data, 'motif')
                    if (motif.length < 3) throw new FormError('Saisissez un motif d’au moins trois caractères.')
                    await post<Mission>(request, path + '/fail', { motif })
                    done('Échec de mission enregistré.')
                  }}><label>Motif d’échec<textarea name="motif" minLength={3} maxLength={500} required /></label></AsyncForm>
                </section>
              </>}
            </div>
          </div>
          <section className="panel detail-secondary"><PanelHeading title="Preuves enregistrées" />
            {proofs.length ? <ul className="resource-list">{proofs.map(item => <li key={item.id}><strong>{item.recipient_name || item.type}</strong><time dateTime={item.created_at}>{dateLabel(item.created_at)}</time></li>)}</ul> :
              <Empty>Aucune preuve disponible.</Empty>}
          </section>
        </>
      })()}
  </>
}
