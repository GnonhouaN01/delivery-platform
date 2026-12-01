import { useCallback, useState } from 'react'
import { Link, useParams } from 'react-router-dom'
import { useAuth } from '../auth/AuthProvider'
import { Empty, ErrorState, Loading, useRemote } from '../components/ui'
import { AsyncForm, FormError, Pagination, PanelHeading, value } from '../components/workflow'
import { pagePath, post } from '../api/workflow'
import type { Address, Customer, Page } from '../api/types'

export function CustomersPage() {
  const { request } = useAuth()
  const [offset, setOffset] = useState(0)
  const load = useCallback((signal: AbortSignal) => request<Page<Customer>>(pagePath('/customers', {}, offset), { signal }), [request, offset])
  const { state, retry } = useRemote(load)

  return <>
    <div className="page-heading"><div><h1>Clients</h1><p>Gérez les clients et leurs adresses de livraison.</p></div>
      <Link className="button secondary" to="/adresses">Toutes les adresses</Link></div>
    <div className="workflow-grid">
      <section className="panel">
        <PanelHeading title="Liste des clients" />
        {state.pending ? <Loading /> : 'error' in state ? <ErrorState error={state.error} retry={retry} /> : <>
          {state.data.items.length ? <ul className="resource-list">{state.data.items.map(customer => <li key={customer.id}>
            <div><strong>{customer.nom}</strong><small>{customer.telephone}{customer.email && ' · ' + customer.email}</small></div>
            <span>{customer.is_active ? 'Actif' : 'Archivé'}</span>
            <Link to={'/clients/' + customer.id + '/adresses'} className="button secondary" aria-label={'Adresses de ' + customer.nom}>Adresses</Link>
          </li>)}</ul> : <Empty>Aucun client à afficher.</Empty>}
          <Pagination page={state.data} onOffset={setOffset} />
        </>}
      </section>
      <section className="panel form-panel">
        <PanelHeading title="Nouveau client" />
        <AsyncForm label="Créer le client" success="Client créé." submit={async data => {
          const nom = value(data, 'nom')
          const telephone = value(data, 'telephone')
          if (nom.length < 2) throw new FormError('Le nom doit contenir au moins deux caractères.')
          if (!telephone) throw new FormError('Le téléphone est obligatoire.')
          await post<Customer>(request, '/customers', { nom, telephone, email: value(data, 'email') || null })
          setOffset(0)
          retry()
        }}>
          <label>Nom<input name="nom" required minLength={2} maxLength={150} /></label>
          <label>Téléphone<input name="telephone" type="tel" required maxLength={30} autoComplete="tel" /></label>
          <label>Adresse e-mail (facultative)<input name="email" type="email" autoComplete="email" /></label>
        </AsyncForm>
      </section>
    </div>
  </>
}

export function AddressesPage() {
  const { id } = useParams()
  return <Addresses key={id || 'all'} customerId={id} />
}

function Addresses({ customerId }: { customerId: string | undefined }) {
  const { request } = useAuth()
  const [offset, setOffset] = useState(0)
  const load = useCallback(async (signal: AbortSignal) => {
    const [page, customer] = await Promise.all([
      request<Page<Address>>(pagePath('/addresses', customerId ? { customer_id: customerId } : {}, offset), { signal }),
      customerId ? request<Customer>('/customers/' + encodeURIComponent(customerId), { signal }) : null,
    ])
    return { page, customer }
  }, [request, offset, customerId])
  const { state, retry } = useRemote(load)

  return <>
    <Link className="back-link" to="/clients">← Retour aux clients</Link>
    <div className="page-heading"><div><h1>Adresses</h1><p>Consultez les adresses et préparez vos prochains départs et destinations.</p></div>
      <Link className="button primary" to={'/livraisons/nouvelle' + (customerId ? '?client=' + encodeURIComponent(customerId) : '')}>Nouvelle livraison</Link></div>
    <div className="workflow-grid">
      <section className="panel"><PanelHeading title={!state.pending && 'data' in state && state.data.customer ? 'Adresses de ' + state.data.customer.nom : 'Liste des adresses'} />
      {state.pending ? <Loading /> : 'error' in state ? <ErrorState error={state.error} retry={retry} /> : <>
        {state.data.page.items.length ? <ul className="resource-list">{state.data.page.items.map(address => <li key={address.id}>
          <div><strong>{address.libelle}</strong><small>{address.adresse}</small></div><span>{address.is_active === false ? 'Archivée' : 'Active'}</span>
        </li>)}</ul> : <Empty>Aucune adresse à afficher.</Empty>}
        <Pagination page={state.data.page} onOffset={setOffset} />
      </>}
      </section>
      <section className="panel form-panel">
        <PanelHeading title="Nouvelle adresse" />
        <AsyncForm label="Créer l’adresse" success="Adresse créée." submit={async data => {
          const libelle = value(data, 'libelle')
          const adresse = value(data, 'adresse')
          if (!libelle || adresse.length < 3) throw new FormError('Saisissez un libellé et une adresse d’au moins trois caractères.')
          const customer = customerId ? Number(customerId) : null
          if (customer !== null && (!Number.isSafeInteger(customer) || customer <= 0)) throw new FormError('Ce client est introuvable.')
          await post<Address>(request, '/addresses', { libelle, adresse, customer_id: customer })
          setOffset(0)
          retry()
        }}>
          <label>Libellé<input name="libelle" required maxLength={100} placeholder="Dépôt, boutique…" /></label>
          <label>Adresse<input name="adresse" required minLength={3} maxLength={255} /></label>
          {!customerId && <p className="field-note">Pour rattacher une adresse à un client, créez-la depuis sa fiche.</p>}
        </AsyncForm>
      </section>
    </div>
  </>
}
