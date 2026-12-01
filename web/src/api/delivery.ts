import type { DashboardSummary, Delivery, DeliveryStatus, Page, Transport } from './types'

export const pageSize = 8
export const labels: Record<DeliveryStatus, string> = {
  EN_ATTENTE: 'En attente', AFFECTEE: 'Affectée', EN_COURS: 'En cours',
  LIVREE: 'Livrée', ECHEC: 'Échouée', ANNULEE: 'Annulée',
}

export function deliveryPage(request: Transport, options: { q?: string; status?: string; offset?: number; limit?: number }, signal?: AbortSignal) {
  const query = new URLSearchParams({ limit: String(options.limit ?? pageSize), offset: String(options.offset ?? 0) })
  if (options.q?.trim()) query.set('q', options.q.trim())
  if (options.status) query.set('status', options.status)
  return request<Page<Delivery>>('/deliveries?' + query, { signal })
}

export function dashboardSummary(request: Transport, from: Date, to: Date, signal?: AbortSignal) {
  const query = new URLSearchParams({ date_from: from.toISOString(), date_to: to.toISOString() })
  return request<DashboardSummary>('/dashboard/summary?' + query, { signal })
}

export function activityBuckets(end: Date, count: number) {
  const labels = new Intl.DateTimeFormat('fr-FR', count === 7 ? { weekday: 'short' } : { day: 'numeric', month: 'short' })
  return Array.from({ length: 7 }, (_, index) => {
    const from = new Date(end)
    const to = new Date(end)
    from.setDate(end.getDate() - (count - 1) + Math.floor(index * count / 7))
    to.setDate(end.getDate() - (count - 1) + Math.floor((index + 1) * count / 7))
    from.setHours(0, 0, 0, 0)
    to.setHours(0, 0, 0, 0)
    to.setMilliseconds(-1)
    return { from, to, label: labels.format(from).replace('.', '') }
  })
}

export const dateLabel = (date: string) => new Intl.DateTimeFormat('fr-FR', { day: 'numeric', month: 'short', year: 'numeric' }).format(new Date(date))
