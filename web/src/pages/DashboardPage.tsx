import { ArrowRight, CalendarDays, CheckCircle2, Clock3, Package, Truck } from 'lucide-react'
import { useCallback, useMemo, useState, type CSSProperties } from 'react'
import { Link } from 'react-router-dom'
import { activityBuckets, dashboardSummary, deliveryPage, labels } from '../api/delivery'
import { statuses, type DeliveryStatus } from '../api/types'
import { useAuth } from '../auth/AuthProvider'
import { DeliveryTable, Empty, ErrorState, Loading, useRemote } from '../components/ui'

const colors: Record<DeliveryStatus, string> = {
  LIVREE: '#315FF5', EN_COURS: '#7392ff', AFFECTEE: '#8b61e7',
  EN_ATTENTE: '#e4ab48', ECHEC: '#ee7483', ANNULEE: '#c7cfde',
}
const legendOrder: DeliveryStatus[] = ['LIVREE', 'EN_COURS', 'AFFECTEE', 'EN_ATTENTE', 'ECHEC', 'ANNULEE']
const number = new Intl.NumberFormat('fr-FR')

export function DashboardPage() {
  const { request } = useAuth()
  const [period, setPeriod] = useState(7)
  const buckets = useMemo(() => activityBuckets(new Date(), period), [period])
  const load = useCallback(async (signal: AbortSignal) => {
    const [summary, recent, ...activity] = await Promise.all([
      dashboardSummary(request, buckets[0]!.from, buckets.at(-1)!.to, signal),
      deliveryPage(request, { limit: 5 }, signal),
      ...buckets.map(bucket => dashboardSummary(request, bucket.from, bucket.to, signal)),
    ])
    return { summary, recent, activity }
  }, [request, buckets])
  const { state, retry } = useRemote(load)
  const currentDate = new Intl.DateTimeFormat('fr-FR', { day: 'numeric', month: 'long', year: 'numeric' }).format(new Date())
  return <>
    <div className="page-heading">
      <div><h1>Tableau de bord</h1><p>Vue d’ensemble de vos livraisons et de vos opérations.</p></div>
      <span className="date-chip"><CalendarDays size={17} /> {currentDate}</span>
    </div>
    <div className="section-heading summary-heading"><div><h2>Aperçu des opérations</h2></div>
      <select value={period} onChange={event => setPeriod(Number(event.target.value))} aria-label="Période du tableau de bord">
        <option value={7}>7 derniers jours</option><option value={14}>14 derniers jours</option><option value={30}>30 derniers jours</option>
      </select>
    </div>
    {state.pending ? <div className="panel"><Loading /></div> : 'error' in state ? <div className="panel"><ErrorState error={state.error} retry={retry} /></div> : (() => {
      const { summary, recent, activity } = state.data
      const counts = summary.deliveries.by_status
      const cards = [
        { label: 'Livraisons totales', count: summary.deliveries.total, icon: Package, tone: 'blue', note: 'Sur la période sélectionnée' },
        { label: 'En cours', count: counts.EN_COURS ?? 0, icon: Truck, tone: 'purple', note: 'Missions en cours' },
        { label: 'Livrées', count: counts.LIVREE ?? 0, icon: CheckCircle2, tone: 'green', note: 'Livraisons terminées' },
        { label: 'En retard', count: summary.deliveries.late, icon: Clock3, tone: 'orange', note: 'Échéance dépassée' },
      ]
      const total = statuses.reduce((sum, status) => sum + (counts[status] ?? 0), 0)
      let previous = 0
      const segments = legendOrder.flatMap(status => {
        const count = counts[status] ?? 0
        if (!count || !total) return []
        const start = previous
        previous += count * 100 / total
        return [colors[status] + ' ' + start + '% ' + previous + '%']
      })
      const max = Math.ceil(Math.max(1, ...activity.map(bucket => bucket.deliveries.total)) / 4) * 4
      return <>
        <div className="metrics">{cards.map(({ label, count, icon: Icon, tone, note }) => <article className="panel metric" key={label}>
          <div className={'metric-icon ' + tone}><Icon size={20} /></div><div><h3>{label}</h3><strong>{number.format(count)}</strong><p>{note}</p></div>
        </article>)}</div>
        <div className="visual-grid">
          <section className="panel visual-panel">
            <div className="section-heading"><div><h2>Activité des livraisons</h2><p>Par date souhaitée</p></div><span className="legend-key"><i />Livraisons</span></div>
            {activity.every(item => item.deliveries.total === 0) ? <Empty>Aucune livraison sur la période.</Empty> :
              <div className="bar-chart" role="group" aria-label="Nombre de livraisons par tranche de dates">
                <div className="axis" aria-hidden="true">{[max, max * .75, max * .5, max * .25, 0].map(value => <span key={value}>{value}</span>)}</div>
                <div className="bar-area">
                  <div className="bar-guides" aria-hidden="true">{[0, 1, 2, 3, 4].map(value => <i key={value} />)}</div>
                  {activity.map((bucket, index) => <div className="bar-column" key={buckets[index]!.from.toISOString()}>
                    <div className="bar-space"><div className="chart-bar" title={number.format(bucket.deliveries.total) + ' livraisons'}
                      role="img" aria-label={buckets[index]!.label + ' : ' + bucket.deliveries.total + ' livraisons'}
                      style={{ '--bar-height': bucket.deliveries.total / max * 100 + '%' } as CSSProperties} /></div>
                    <span>{buckets[index]!.label}</span>
                  </div>)}
                </div>
              </div>}
          </section>
          <section className="panel visual-panel breakdown">
            <div className="section-heading"><div><h2>Répartition des missions</h2><p>Par statut de livraison</p></div></div>
            {total === 0 ? <Empty>Aucune mission sur la période.</Empty> : <div className="breakdown-body">
              <div className="donut" style={{ background: 'conic-gradient(' + segments.join(',') + ')' }}><div><strong>{number.format(total)}</strong><span>Livraisons</span></div></div>
              <ul className="status-legend">{legendOrder.map(status => <li key={status}><i style={{ backgroundColor: colors[status] }} /><span>{labels[status]}</span><strong>{number.format(counts[status] ?? 0)}</strong></li>)}</ul>
            </div>}
          </section>
        </div>
        <section className="panel recent">
          <div className="section-heading"><div><h2>Livraisons récentes</h2><p>Dernières livraisons créées</p></div>
            <Link className="button secondary" to="/livraisons">Toutes les livraisons <ArrowRight size={15} /></Link></div>
          <DeliveryTable items={recent.items} />
        </section>
      </>
    })()}
  </>
}
