import { ApiError } from './client'
import { statuses, type Address, type Customer, type DashboardSummary, type Delivery, type DeliveryStatus, type Driver, type History, type Page, type Transport, type User, type Vehicle } from './types'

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

export function createDemoRequest(): Transport {
  const deliveries = [...dataset]
  const customers: Customer[] = companies.map((nom, index) => ({
    id: index + 1, nom, telephone: '+225 01 02 03 04 05', email: null, is_active: true,
  }))
  const addresses: Address[] = [
    { id: 1, libelle: 'Dépôt principal', adresse: 'Zone 4, Abidjan', is_active: true, customer_id: null },
    ...places.map((adresse, index) => ({ id: index + 2, libelle: 'Destination ' + (index + 1), adresse, is_active: true, customer_id: index + 1 })),
  ]
  const availableDrivers: Driver[] = drivers.map((nom, index) => ({
    id: index + 1, user: { nom }, telephone: '+225 01 02 03 04 05', is_assignable: true,
  }))
  const availableVehicles: Vehicle[] = ['AB 024 CI', 'CD 142 CI', 'EF 276 CI'].map((immatriculation, index) => ({
    id: index + 1, immatriculation, marque: 'Renault', modele: 'Kangoo', capacity_kg: 650, is_assignable: true,
  }))
  const histories = new Map<number, History[]>()
  function transition(row: Delivery, status: DeliveryStatus, assignment: Delivery['assignment'], motif: string | null) {
    const previous = histories.get(row.id) ?? []
    histories.set(row.id, [...previous, { id: previous.length + 1, old_status: row.status, new_status: status,
      motif, changed_by_id: demoUser.id, changed_at: new Date().toISOString() }])
    const updated = { ...row, status, assignment }
    deliveries[deliveries.findIndex(item => item.id === row.id)] = updated
    return updated
  }

  return async <T>(path: string, init?: RequestInit) => {
    if (init?.signal?.aborted) throw new DOMException('Aborted', 'AbortError')
    const url = new URL(path, 'https://demo.invalid')
    const method = init?.method ?? 'GET'
    const body = typeof init?.body === 'string' ? JSON.parse(init.body) : {}
    const limit = Number(url.searchParams.get('limit') ?? 8)
    const offset = Number(url.searchParams.get('offset') ?? 0)
    const paged = <R>(items: R[]): Page<R> => ({ items: items.slice(offset, offset + limit), total: items.length, limit, offset })
    const active = (id: number, kind: 'driver' | 'vehicle') => deliveries.some(row =>
      (row.status === 'AFFECTEE' || row.status === 'EN_COURS') && row.assignment?.[kind].id === id)
    const conflict = () => new ApiError(409, 'Invalid demo state')

    if (url.pathname === '/customers') {
      if (method === 'POST') {
        const customer: Customer = { id: customers.length + 1, nom: body.nom, telephone: body.telephone, email: body.email, is_active: true }
        customers.unshift(customer)
        return customer as T
      }
      return paged(customers) as T
    }
    if (url.pathname.startsWith('/customers/')) {
      const customer = customers.find(item => String(item.id) === url.pathname.split('/').at(-1))
      if (!customer) throw new ApiError(404, 'Not Found')
      return customer as T
    }
    if (url.pathname === '/addresses') {
      if (method === 'POST') {
        const address: Address = { id: addresses.length + 1, libelle: body.libelle, adresse: body.adresse, customer_id: body.customer_id, is_active: true }
        addresses.unshift(address)
        return address as T
      }
      const customer = url.searchParams.get('customer_id')
      return paged(addresses.filter(item => !customer || String(item.customer_id) === customer)) as T
    }
    if (url.pathname === '/drivers') return paged(availableDrivers.filter(row => !active(row.id, 'driver'))) as T
    if (url.pathname === '/vehicles') return paged(availableVehicles.filter(row => !active(row.id, 'vehicle'))) as T
    if (url.pathname === '/deliveries') {
      if (method === 'POST') {
        const customer = customers.find(row => row.id === body.customer_id)
        const pickup = addresses.find(row => row.id === body.pickup_address_id)
        const destination = addresses.find(row => row.id === body.destination_address_id)
        if (!customer || !pickup || !destination || pickup.id === destination.id) throw new ApiError(422, 'Invalid demo form')
        const id = Math.max(...deliveries.map(row => row.id)) + 1
        const created_at = new Date().toISOString()
        const row: Delivery = { id, reference: 'LIV-' + String(id).padStart(6, '0'), status: 'EN_ATTENTE',
          date_souhaitee: body.date_souhaitee, created_at, consignes: body.consignes, customer, pickup_address: pickup,
          destination_address: destination, assignment: null }
        deliveries.unshift(row)
        histories.set(id, [{ id: 1, old_status: null, new_status: row.status, motif: null, changed_at: created_at, changed_by_id: demoUser.id }])
        return row as T
      }
      const q = url.searchParams.get('q')?.toLocaleLowerCase('fr') ?? ''
      const status = url.searchParams.get('status')
      const matches = deliveries.filter(item => (!status || status === item.status) &&
        (item.reference.toLowerCase().includes(q) || item.customer.nom.toLocaleLowerCase('fr').includes(q)))
      return paged(matches) as T
    }
    if (url.pathname.startsWith('/deliveries/')) {
      const [, , id, operation] = url.pathname.split('/')
      const row = deliveries.find(item => String(item.id) === id)
      if (!row) throw new ApiError(404, 'Not Found')
      if (!operation && method === 'PATCH') {
        if (!['AFFECTEE', 'EN_ATTENTE'].includes(row.status)) throw conflict()
        const customer = customers.find(item => item.id === body.customer_id)
        const pickup_address = addresses.find(item => item.id === body.pickup_address_id)
        const destination_address = addresses.find(item => item.id === body.destination_address_id)
        if (!customer || !pickup_address || !destination_address || pickup_address.id === destination_address.id) {
          throw new ApiError(422, 'Invalid demo form')
        }
        const updated = { ...row, customer, pickup_address, destination_address, date_souhaitee: body.date_souhaitee, consignes: body.consignes }
        deliveries[deliveries.indexOf(row)] = updated
        return updated as T
      }
      if (operation === 'history') return (histories.get(row.id) ?? []) as T
      if (operation === 'proofs') return [] as T
      if (operation === 'assign' && method === 'POST') {
        const driver = availableDrivers.find(item => item.id === body.driver_id && !active(item.id, 'driver'))
        const vehicle = availableVehicles.find(item => item.id === body.vehicle_id && !active(item.id, 'vehicle'))
        if (row.status !== 'EN_ATTENTE' || !driver || !vehicle) throw conflict()
        return transition(row, 'AFFECTEE', { driver, vehicle, assigned_at: new Date().toISOString() }, null) as T
      }
      if (operation === 'unassign' && method === 'POST') {
        if (row.status !== 'AFFECTEE') throw conflict()
        return transition(row, 'EN_ATTENTE', null, body.motif ?? null) as T
      }
      if (operation === 'cancel' && method === 'POST') {
        if (!['AFFECTEE', 'EN_ATTENTE'].includes(row.status)) throw conflict()
        return transition(row, 'ANNULEE', null, body.motif) as T
      }
      return row as T
    }
    if (url.pathname === '/dashboard/summary') {
      const date_from = url.searchParams.get('date_from')
      const date_to = url.searchParams.get('date_to')
      const rows = deliveries.filter(item => (!date_from || item.date_souhaitee >= date_from) && (!date_to || item.date_souhaitee <= date_to))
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
}

export const demoRequest = createDemoRequest()
