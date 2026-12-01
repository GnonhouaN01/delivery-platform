import type { Address, Customer, Delivery, Driver, Page, Transport, Vehicle } from './types'

export const pagePath = (path: string, filters: Record<string, string> = {}, offset = 0, limit = 20) =>
  path + '?' + new URLSearchParams({ limit: String(limit), offset: String(offset), ...filters })

export async function catalog<T>(request: Transport, path: string, filters: Record<string, string>, signal: AbortSignal) {
  const items: T[] = []
  let offset = 0
  do {
    const page = await request<Page<T>>(pagePath(path, filters, offset, 100), { signal })
    items.push(...page.items)
    offset += page.items.length
    if (!page.items.length || offset >= page.total) break
  } while (true)
  return items
}

export const activeCustomers = (request: Transport, signal: AbortSignal) =>
  catalog<Customer>(request, '/customers', { is_active: 'true', sort_by: 'nom', order: 'asc' }, signal)

export const activeAddresses = (request: Transport, signal: AbortSignal) =>
  catalog<Address>(request, '/addresses', { is_active: 'true' }, signal)

export async function assignableDrivers(request: Transport, signal: AbortSignal) {
  const rows = await catalog<Driver>(request, '/drivers', {
    is_active: 'true', status: 'ACTIVE', availability: 'AVAILABLE', sort_by: 'nom', order: 'asc',
  }, signal)
  return rows.filter(row => row.is_assignable)
}

export async function assignableVehicles(request: Transport, signal: AbortSignal) {
  const rows = await catalog<Vehicle>(request, '/vehicles', {
    is_active: 'true', status: 'AVAILABLE', sort_by: 'immatriculation', order: 'asc',
  }, signal)
  return rows.filter(row => row.is_assignable)
}

export const post = <T>(request: Transport, path: string, body?: object, method: 'POST' | 'PATCH' = 'POST') =>
  request<T>(path, {
    method,
    ...(body === undefined ? {} : { headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body) }),
  })

export const action = (request: Transport, id: number, name: 'assign' | 'unassign' | 'cancel', body?: object) =>
  post<Delivery>(request, '/deliveries/' + id + '/' + name, body)
