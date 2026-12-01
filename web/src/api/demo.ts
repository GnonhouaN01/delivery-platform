import { ApiError } from './client'
import { statuses, type DashboardSummary, type Delivery, type DeliveryStatus, type Page, type Transport, type User } from './types'

export const demoUser: User = {
  id: 1, nom: 'Aïcha Traoré', email: 'demo@example.invalid', is_active: true,
  role: { code: 'ADMIN', libelle: 'Administration' }, created_at: new Date().toISOString(),
}

const companies = ['Maison Amani', 'Marché des Lagunes', 'Studio Kawa', 'L’Atelier Nimba', 'Kora Distribution', 'Maison Sika', 'Café Baobab', 'Atelier Azur']
const drivers = ['Yao Kouamé', 'Mariam Touré', 'Ibrahim Koné', 'Aminata Diallo']
const places = ['Cocody, Abidjan', 'Marcory, Abidjan', 'Plateau, Abidjan', 'Treichville, Abidjan']
const week = [26, 37, 31, 48, 40, 39, 27]
const distribution: DeliveryStatus[] = ['LIVREE', 'LIVREE', 'LIVREE', 'EN_COURS', 'LIVREE', 'AFFECTEE', 'EN_ATTENTE', 'LIVREE', 'LIVREE', 'ECHEC', 'EN_COURS', 'ANNULEE']
const dataset: Delivery[] = week.flatMap((count, day) => Array.from({ length: count }, (_, index) => {
  const id = 24580 + week.slice(0, day).reduce((sum, part) => sum + part, 0) + index
  const date = new Date()
  date.setDate(date.getDate() - 6 + day)
  date.setHours(8 + index % 10, index % 60, 0, 0)
  const status = distribution[(index + day) % distribution.length]!
  return {
    id, reference: 'LIV-' + String(id).padStart(6, '0'), status,
    date_souhaitee: date.toISOString(), created_at: date.toISOString(), consignes: null,
    customer: { id: index % companies.length + 1, nom: companies[index % companies.length]!, telephone: '' },
    pickup_address: { id: 1, libelle: 'Dépôt principal', adresse: 'Zone 4, Abidjan' },
    destination_address: { id: 2, libelle: 'Destination', adresse: places[index % places.length]! },
    assignment: status === 'EN_ATTENTE' ? null : {
      driver: { user: { nom: drivers[index % drivers.length]! } }, vehicle: { immatriculation: 'AB 024 CI' },
    },
  }
})).reverse()

export const demoRequest: Transport = async <T>(path: string, init?: RequestInit) => {
  if (init?.signal?.aborted) throw new DOMException('Aborted', 'AbortError')
  const url = new URL(path, 'https://demo.invalid')
  if (url.pathname === '/deliveries') {
    const q = url.searchParams.get('q')?.toLocaleLowerCase('fr') ?? ''
    const status = url.searchParams.get('status')
    const matches = dataset.filter(item => (!status || status === item.status) &&
      (item.reference.toLowerCase().includes(q) || item.customer.nom.toLocaleLowerCase('fr').includes(q)))
    const limit = Number(url.searchParams.get('limit') ?? 8)
    const offset = Number(url.searchParams.get('offset') ?? 0)
    const page: Page<Delivery> = { items: matches.slice(offset, offset + limit), total: matches.length, limit, offset }
    return page as T
  }
  if (url.pathname.startsWith('/deliveries/')) {
    const row = dataset.find(item => String(item.id) === url.pathname.split('/').at(-1))
    if (!row) throw new ApiError(404, 'Not Found')
    return row as T
  }
  if (url.pathname === '/dashboard/summary') {
    const date_from = url.searchParams.get('date_from')
    const date_to = url.searchParams.get('date_to')
    const rows = dataset.filter(item => (!date_from || item.date_souhaitee >= date_from) && (!date_to || item.date_souhaitee <= date_to))
    const by_status = Object.fromEntries(statuses.map(status => [status, rows.filter(row => row.status === status).length])) as Record<DeliveryStatus, number>
    const summary: DashboardSummary = {
      generated_at: new Date().toISOString(), period: { date_from, date_to },
      deliveries: { total: rows.length, by_status, late: rows.filter(row => row.status === 'EN_COURS' && new Date(row.date_souhaitee).getTime() < Date.now()).length },
      success_rate_percent: null,
    }
    return summary as T
  }
  throw new ApiError(404, 'Not Found')
}
