import { Download } from 'lucide-react'
import { useCallback, useEffect, useRef, useState } from 'react'
import { Link } from 'react-router-dom'
import { errorMessage } from '../api/client'
import { labels } from '../api/delivery'
import type { ReportFormat, ReportRow } from '../api/supervision'
import { statuses, type DashboardSummary, type Driver, type Page, type Vehicle } from '../api/types'
import { catalog, pagePath } from '../api/workflow'
import { useAuth } from '../auth/AuthProvider'
import { DateRangeFields, formatTime, timeRange } from '../components/supervision'
import { Badge, Empty, ErrorState, Loading, useRemote } from '../components/ui'
import { AsyncForm, PanelHeading, Pagination, value } from '../components/workflow'

export async function saveReport(response: Response, format: ReportFormat) {
  const mime = format === 'csv' ? 'text/csv' : 'application/pdf'
  if (response.headers.get('Content-Type')?.split(';')[0]?.trim().toLowerCase() !== mime) {
    throw new Error('Format de réponse inattendu')
  }
  const serverName = /filename="([A-Za-z0-9_\-.]+)"/i.exec(response.headers.get('Content-Disposition') ?? '')?.[1]
  const filename = serverName?.endsWith('.' + format) ? serverName : 'livraisons.' + format
  const url = URL.createObjectURL(await response.blob())
  const link = document.createElement('a')
  link.href = url
  link.download = filename
  try {
    document.body.append(link)
    link.click()
  } finally {
    link.remove()
    setTimeout(() => URL.revokeObjectURL(url), 1_000)
  }
}

export function ReportsPage() {
  const { request, download, demo } = useAuth()
  const [filters, setFilters] = useState<Record<string, string>>({})
  const [summaryFilters, setSummaryFilters] = useState<Record<string, string>>({})
  const [offset, setOffset] = useState(0)
  const [delimiter, setDelimiter] = useState('semicolon')
  const [exporting, setExporting] = useState<ReportFormat | null>(null)
  const [exportError, setExportError] = useState('')
  const exportRequest = useRef<AbortController | null>(null)
  useEffect(() => () => { exportRequest.current?.abort() }, [])

  const loadRows = useCallback((signal: AbortSignal) =>
    request<Page<ReportRow>>(pagePath('/reports/deliveries', filters, offset, 25), { signal }), [request, filters, offset])
  const loadSummary = useCallback((signal: AbortSignal) =>
    request<DashboardSummary>('/dashboard/summary?' + new URLSearchParams(summaryFilters), { signal }), [request, summaryFilters])
  const loadResources = useCallback((signal: AbortSignal) => Promise.all([
    catalog<Driver>(request, '/drivers', { sort_by: 'nom', order: 'asc' }, signal),
    catalog<Vehicle>(request, '/vehicles', { sort_by: 'immatriculation', order: 'asc' }, signal),
  ]), [request])
  const table = useRemote(loadRows)
  const summary = useRemote(loadSummary)
  const resources = useRemote(loadResources)

  async function exportReport(format: ReportFormat) {
    if (demo || exportRequest.current) return
    const active = new AbortController()
    exportRequest.current = active
    setExporting(format)
    setExportError('')
    const params = new URLSearchParams({ ...filters, format })
    if (format === 'csv') params.set('delimiter', delimiter)
    try {
      const response = await download('/reports/deliveries/export?' + params, format === 'csv' ? 'text/csv' : 'application/pdf', active.signal)
      if (!active.signal.aborted) await saveReport(response, format)
    } catch (cause) {
      if (!active.signal.aborted) setExportError(errorMessage(cause))
    } finally {
      exportRequest.current = null
      if (!active.signal.aborted) setExporting(null)
    }
  }

  return <>
    <div className="page-heading"><div><h1>Rapports</h1><p>Statistiques, détail des livraisons et exports.</p></div></div>
    <section className="panel form-panel">
      <PanelHeading title="Filtres du rapport" />
      <AsyncForm label="Appliquer les filtres" submit={async data => {
        const shared = timeRange(data)
        for (const field of ['driver_id', 'vehicle_id']) {
          const id = value(data, field)
          if (id) shared[field] = id
        }
        const next = { ...shared }
        if (value(data, 'status')) next.status = value(data, 'status')
        if (data.has('late_only')) next.late_only = 'true'
        setOffset(0)
        setSummaryFilters(shared)
        setFilters(next)
      }}>
        <div className="supervision-filters">
          <DateRangeFields />
          {resources.state.pending ? <p className="field-note">Chargement des ressources…</p> : 'error' in resources.state ? <>
            <p className="field-note" role="alert">Les chauffeurs et véhicules sont indisponibles.</p>
            <button type="button" className="button secondary" onClick={resources.retry}>Recharger les ressources</button>
          </> : <>
            <label>Chauffeur<select name="driver_id"><option value="">Tous les chauffeurs</option>
              {resources.state.data[0].map(driver => <option key={driver.id} value={driver.id}>{driver.user.nom}</option>)}
            </select></label>
            <label>Véhicule<select name="vehicle_id"><option value="">Tous les véhicules</option>
              {resources.state.data[1].map(vehicle => <option key={vehicle.id} value={vehicle.id}>{vehicle.immatriculation}</option>)}
            </select></label>
          </>}
          <label>Statut<select name="status"><option value="">Tous les statuts</option>
            {statuses.map(status => <option key={status} value={status}>{labels[status]}</option>)}</select></label>
          <label className="check-filter"><input name="late_only" type="checkbox" /> En retard uniquement</label>
        </div>
      </AsyncForm>
    </section>
    <section className="panel detail-secondary">
      <PanelHeading title="Statistiques par statut" />
      {summary.state.pending ? <Loading /> : 'error' in summary.state ? <ErrorState error={summary.state.error} retry={summary.retry} /> : (() => {
        const { deliveries, success_rate_percent, period } = summary.state.data
        const peak = Math.max(1, ...Object.values(deliveries.by_status))
        return <div className="report-chart">
          <p className="field-note">La synthèse suit la période, le chauffeur et le véhicule. Le statut et les retards seuls filtrent le tableau et les exports.</p>
          <p className="field-note">{period.date_from ? 'Depuis ' + formatTime(period.date_from) : 'Depuis le début'}{period.date_to ? ' · Jusqu’au ' + formatTime(period.date_to) : ''}</p>
          <p><strong>{deliveries.total}</strong> livraisons · <strong>{deliveries.late}</strong> en retard · Taux de réussite {success_rate_percent === null ? '—' : success_rate_percent + ' %'}</p>
          <ul aria-label="Répartition des livraisons">
            {statuses.map(status => <li key={status}><span>{labels[status]}</span>
              <span className="report-meter" aria-hidden="true"><i style={{ width: 100 * deliveries.by_status[status] / peak + '%' }} /></span>
              <strong>{deliveries.by_status[status]}</strong></li>)}
          </ul>
        </div>
      })()}
    </section>
    <section className="panel detail-secondary">
      <PanelHeading title="Détail des livraisons" />
      <div className="supervision-toolbar">
        {demo ? <p className="field-note">Les fichiers d’export sont disponibles en mode connecté.</p> : <>
          <label>Séparateur CSV <select value={delimiter} onChange={event => setDelimiter(event.target.value)}>
            <option value="semicolon">Point-virgule</option><option value="comma">Virgule</option>
          </select></label>
          <button type="button" className="button secondary" disabled={!!exporting} onClick={() => void exportReport('csv')}><Download size={16} />
            {exporting === 'csv' ? 'Export en cours…' : 'Exporter en CSV'}</button>
          <button type="button" className="button secondary" disabled={!!exporting} onClick={() => void exportReport('pdf')}><Download size={16} />
            {exporting === 'pdf' ? 'Export en cours…' : 'Exporter en PDF'}</button>
        </>}
      </div>
      {exportError && <p className="form-error feedback" role="alert">{exportError}</p>}
      {table.state.pending ? <Loading /> : 'error' in table.state ? <ErrorState error={table.state.error} retry={table.retry} /> : <>
        {table.state.data.items.length ? <div className="table-wrap"><table>
          <thead><tr>{['Référence', 'Statut', 'Date souhaitée', 'Chauffeur', 'Véhicule', 'Début', 'Fin', 'Retard', 'Motif'].map(label => <th key={label} scope="col">{label}</th>)}</tr></thead>
          <tbody>{table.state.data.items.map(row => <tr key={row.delivery_id}>
            <td><Link className="reference" to={'/livraisons/' + row.delivery_id}>{row.reference}</Link></td>
            <td><Badge status={row.status} /></td><td>{formatTime(row.date_souhaitee)}</td>
            <td>{row.driver_nom ?? '—'}</td><td>{row.vehicle_plate ?? '—'}</td>
            <td>{row.started_at ? formatTime(row.started_at) : '—'}</td>
            <td>{row.ended_at ? formatTime(row.ended_at) : '—'}</td>
            <td>{row.is_late ? (row.delay_minutes === null ? 'Oui' : row.delay_minutes + ' min') : '—'}</td>
            <td>{row.motif ?? '—'}</td>
          </tr>)}</tbody>
        </table></div> : <Empty>Aucune livraison pour ces filtres.</Empty>}
        <Pagination page={table.state.data} onOffset={setOffset} />
      </>}
    </section>
  </>
}
