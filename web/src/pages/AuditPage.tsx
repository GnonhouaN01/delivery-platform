import { useCallback, useState } from 'react'
import { auditActions, type AuditEntry } from '../api/supervision'
import { useAuth } from '../auth/AuthProvider'
import type { Page } from '../api/types'
import { pagePath } from '../api/workflow'
import { DateRangeFields, formatTime, timeRange } from '../components/supervision'
import { Empty, ErrorState, Loading, useRemote } from '../components/ui'
import { AsyncForm, PanelHeading, Pagination, value } from '../components/workflow'

const detailsLabels: Record<string, string> = {
  role: 'Rôle', fields: 'Champs modifiés', is_active: 'Actif', user_id: 'Compte',
  status: 'Statut', availability: 'Disponibilité', type: 'Type de véhicule', customer_id: 'Client',
  driver_id: 'Chauffeur', vehicle_id: 'Véhicule', was_assigned: 'Était affectée',
  format: 'Format', rows: 'Lignes', filtered_by: 'Filtres', returned: 'Positions retournées',
  total: 'Total', proof_id: 'Preuve', deleted: 'Entrées supprimées', retention_days: 'Rétention (jours)',
}

function displayDetail(value: unknown): string | null {
  if (typeof value === 'boolean') return value ? 'Oui' : 'Non'
  if (typeof value === 'number' && Number.isSafeInteger(value)) return String(value)
  // Le backend projette ces valeurs sur des codes et des noms de champs autorisés.
  if (typeof value === 'string' && /^[a-z_]{1,32}$/i.test(value)) return value
  if (Array.isArray(value) && value.length && value.every(item => typeof item === 'string' && /^[a-z_]{1,32}$/i.test(item))) {
    return value.join(', ')
  }
  return null
}

export function AuditPage() {
  const { request } = useAuth()
  const [filters, setFilters] = useState<Record<string, string>>({})
  const [offset, setOffset] = useState(0)
  const load = useCallback((signal: AbortSignal) =>
    request<Page<AuditEntry>>(pagePath('/audit-logs', filters, offset, 25), { signal }), [request, filters, offset])
  const { state, retry } = useRemote(load)
  return <>
    <div className="page-heading"><div><h1>Journal d’audit</h1><p>Historique des opérations sensibles.</p></div></div>
    <section className="panel form-panel">
      <PanelHeading title="Filtres du journal" />
      <AsyncForm label="Appliquer les filtres" submit={async data => {
        const next = timeRange(data)
        for (const field of ['action', 'actor_id', 'target_type', 'target_id']) {
          const input = value(data, field)
          if (input) next[field] = input
        }
        setOffset(0)
        setFilters(next)
      }}>
        <div className="supervision-filters">
          <DateRangeFields />
          <label>Action<select name="action"><option value="">Toutes les actions</option>
            {Object.entries(auditActions).map(([code, label]) => <option key={code} value={code}>{label}</option>)}</select></label>
          <label>Identifiant de l’auteur<input type="number" min={1} step={1} name="actor_id" /></label>
          <label>Type de cible<input name="target_type" maxLength={30} /></label>
          <label>Identifiant de la cible<input type="number" min={1} step={1} name="target_id" /></label>
        </div>
      </AsyncForm>
    </section>
    <section className="panel detail-secondary">
      <PanelHeading title="Événements" />
      {state.pending ? <Loading /> : 'error' in state ? <ErrorState error={state.error} retry={retry} /> : <>
        {state.data.items.length ? <ul className="resource-list">{state.data.items.map(entry => {
          const details = Object.entries(detailsLabels).flatMap(([key, term]) => {
            const text = displayDetail(entry.details[key])
            return text === null ? [] : [{ key, term, text }]
          })
          return <li key={entry.id}><div>
            <strong>{auditActions[entry.action] ?? entry.action}</strong>
            <small>Auteur {entry.actor_id === null ? 'non renseigné' : 'nº ' + entry.actor_id}
              {entry.target_type && ' · Cible ' + entry.target_type + (entry.target_id === null ? '' : ' nº ' + entry.target_id)}</small>
            {details.length > 0 && <details className="audit-details"><summary>Détails autorisés</summary>
              <dl>{details.map(({ key, term, text }) => <div key={key}><dt>{term}</dt><dd>{text}</dd></div>)}</dl>
            </details>}
          </div><time dateTime={entry.created_at}>{formatTime(entry.created_at)}</time></li>
        })}</ul> : <Empty>Aucun événement à afficher.</Empty>}
        <Pagination page={state.data} onOffset={setOffset} />
      </>}
    </section>
  </>
}
