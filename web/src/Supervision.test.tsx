import { cleanup, fireEvent, render, screen } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { MemoryRouter } from 'react-router-dom'
import { afterEach, expect, it, vi } from 'vitest'
import { App } from './App'
import { demoRequest, demoUser } from './api/demo'
import type { Delivery, Page } from './api/types'
import { AuthProvider } from './auth/AuthProvider'

const now = '2026-12-01T09:00:00Z'
const page = <T,>(items: T[]) => ({ items, total: items.length, offset: 0, limit: 20 })
const fallback = () => Response.json({ ...page([]), unread_count: 0 })

function mount(path: string, role: 'ADMIN' | 'MANAGER' | 'DRIVER', routes: (url: URL, init: RequestInit | undefined) => Response = fallback) {
  const fetcher = vi.fn(async (input: RequestInfo | URL, init?: RequestInit) => {
    const url = new URL(String(input), 'https://app.invalid')
    if (url.pathname.endsWith('/auth/login')) return Response.json({ access_token: 'fixture-access', refresh_token: 'fixture-refresh', token_type: 'bearer' })
    if (url.pathname.endsWith('/auth/me')) return Response.json({ ...demoUser, role: { code: role, libelle: role } })
    if (url.pathname.endsWith('/ws/ticket')) return new Response(null, { status: 403 })
    return routes(url, init)
  })
  render(<MemoryRouter initialEntries={[path]}><AuthProvider fetcher={fetcher}><App /></AuthProvider></MemoryRouter>)
  return fetcher
}

function login() {
  fireEvent.change(screen.getByLabelText('Adresse e-mail'), { target: { value: 'test@example.invalid' } })
  fireEvent.change(screen.getByLabelText('Mot de passe', { selector: 'input' }), { target: { value: 'mot-de-passe-fictif' } })
  fireEvent.click(screen.getByRole('button', { name: 'Se connecter' }))
}

afterEach(() => { cleanup(); vi.restoreAllMocks() })

it.each(['MANAGER', 'DRIVER'] as const)('bloque l’accès direct au journal pour %s', async role => {
  const fetcher = mount('/audit', role)
  login()
  expect(await screen.findByText('Le journal d’audit est réservé aux administrateurs.')).toBeTruthy()
  expect(fetcher.mock.calls.some(([url]) => String(url).includes('/audit-logs'))).toBe(false)
})

it('utilise les filtres et la pagination du journal sans afficher IP, données brutes ni valeurs non autorisées', async () => {
  const fetcher = mount('/audit', 'ADMIN', url => {
    if (!url.pathname.endsWith('/audit-logs')) return fallback()
    return Response.json({ ...page([{ id: 1, action: 'REPORT_EXPORTED', actor_id: 12, target_type: null, target_id: null,
      created_at: now, ip: '192.0.2.1', details: { format: 'csv', rows: 2, email: 'private@example.invalid', status: 'private@example.invalid' } }]), total: 55, limit: 25 })
  })
  const user = userEvent.setup()
  login()
  await screen.findByText('Auteur nº 12')
  await user.click(screen.getByText('Détails autorisés'))
  expect(screen.getByText('csv')).toBeTruthy()
  expect(document.body.textContent).not.toMatch(/192\.0\.2\.1|private@example\.invalid/)
  await user.selectOptions(screen.getByLabelText('Action'), 'REPORT_EXPORTED')
  await user.type(screen.getByLabelText('Identifiant de l’auteur'), '12')
  await user.click(screen.getByRole('button', { name: 'Appliquer les filtres' }))
  await user.click(await screen.findByRole('button', { name: 'Page suivante' }))
  const queries = fetcher.mock.calls.map(([url]) => new URL(String(url), 'https://app.invalid'))
  expect(queries.some(url => url.searchParams.get('offset') === '25'
    && url.searchParams.get('action') === 'REPORT_EXPORTED' && url.searchParams.get('actor_id') === '12')).toBe(true)
})

it('affiche une position ancienne et une mission sans position lorsque le direct est refusé', async () => {
  const source = await demoRequest<Page<Delivery>>('/deliveries?status=EN_COURS&limit=2')
  const deliveries = source.items.map((item, index) => ({
    ...item, assignment: { ...item.assignment!, driver: { id: index + 1, user: { nom: 'Chauffeur ' + (index + 1) } } },
  }))
  mount('/suivi', 'MANAGER', url => {
    if (url.pathname.endsWith('/fleet/locations')) return Response.json({ generated_at: now, stale_after_seconds: 60, items: [{
      driver_id: 1, driver_nom: 'Chauffeur 1', delivery_id: deliveries[0]!.id, delivery_reference: deliveries[0]!.reference,
      latitude: 5.3, longitude: -4, accuracy_m: 5, recorded_at: now, age_seconds: 180, is_recent: false,
    }] })
    if (url.pathname.endsWith('/deliveries')) return Response.json(page(deliveries))
    return fallback()
  })
  login()
  expect(await screen.findByText('Position ancienne')).toBeTruthy()
  expect(screen.getByText('Aucune position reçue.')).toBeTruthy()
  expect(screen.getByText(/Accès au direct refusé/)).toBeTruthy()
})

it('permet au chauffeur de lire ses notifications et actualise le compteur', async () => {
  let read = false
  const fetcher = mount('/notifications', 'DRIVER', (url, init) => {
    if (url.pathname.endsWith('/notifications/9/read') && init?.method === 'PATCH') {
      read = true
      return Response.json({ id: 9 })
    }
    return Response.json({ ...page([{ id: 9, type: 'MISSION_ASSIGNED', titre: 'Mission disponible', message: 'Une nouvelle mission',
      delivery_id: 18, read_at: read ? now : null, created_at: now }]), unread_count: read ? 0 : 1 })
  })
  const user = userEvent.setup()
  login()
  expect(await screen.findByRole('link', { name: 'Notifications, 1 non lues' })).toBeTruthy()
  expect((await screen.findByRole('link', { name: 'Consulter la livraison' })).getAttribute('href')).toBe('/missions/18')
  await user.click(screen.getByRole('button', { name: 'Marquer comme lue' }))
  expect(await screen.findByRole('link', { name: 'Notifications, 0 non lues' })).toBeTruthy()
  expect(await screen.findByText('Lue')).toBeTruthy()
  expect(fetcher.mock.calls.some(([url]) => String(url).includes('/ws/'))).toBe(false)
})

it('applique les filtres des rapports et télécharge les fichiers authentifiés produits par FastAPI', async () => {
  const downloads: string[] = []
  const create = vi.fn(() => 'blob:https://app.invalid/report')
  const revoke = vi.fn()
  Object.defineProperty(URL, 'createObjectURL', { value: create, configurable: true })
  Object.defineProperty(URL, 'revokeObjectURL', { value: revoke, configurable: true })
  vi.spyOn(HTMLAnchorElement.prototype, 'click').mockImplementation(function (this: HTMLAnchorElement) { downloads.push(this.download) })
  const fetcher = mount('/rapports', 'MANAGER', (url, init) => {
    if (url.pathname.endsWith('/dashboard/summary')) return Response.json({
      period: { date_from: now, date_to: null }, deliveries: { total: 0, late: 0, by_status: {} }, success_rate_percent: null,
    })
    if (url.pathname.endsWith('/reports/deliveries/export')) {
      const format = url.searchParams.get('format')!
      const headers = new Headers(init?.headers)
      expect(headers.get('authorization')).toBe('Bearer fixture-access')
      const mime = format === 'csv' ? 'text/csv' : 'application/pdf'
      expect(headers.get('accept')).toBe(mime)
      return new Response('data', { headers: { 'Content-Type': mime, 'Content-Disposition': 'attachment; filename="livraisons.' + format + '"' } })
    }
    return fallback()
  })
  const user = userEvent.setup()
  try {
    login()
    await screen.findByRole('heading', { name: 'Rapports', level: 1 })
    fireEvent.change(screen.getByLabelText('Du (heure locale)'), { target: { value: '2026-12-01T08:00' } })
    await user.selectOptions(screen.getByLabelText('Statut'), 'EN_COURS')
    await user.click(screen.getByLabelText('En retard uniquement'))
    await user.click(screen.getByRole('button', { name: 'Appliquer les filtres' }))
    await user.selectOptions(screen.getByLabelText('Séparateur CSV'), 'comma')
    await user.click(screen.getByRole('button', { name: 'Exporter en CSV' }))
    await vi.waitFor(() => expect(downloads).toEqual(['livraisons.csv']))
    await user.click(screen.getByRole('button', { name: 'Exporter en PDF' }))
    await vi.waitFor(() => expect(downloads).toEqual(['livraisons.csv', 'livraisons.pdf']))
    const urls = fetcher.mock.calls.map(([url]) => new URL(String(url), 'https://app.invalid'))
    expect(urls.some(url => url.pathname.endsWith('/reports/deliveries')
      && url.searchParams.get('status') === 'EN_COURS' && !!url.searchParams.get('date_from'))).toBe(true)
    expect(urls.some(url => url.pathname.endsWith('/export') && url.searchParams.get('format') === 'csv'
      && url.searchParams.get('late_only') === 'true' && url.searchParams.get('delimiter') === 'comma')).toBe(true)
    expect(urls.filter(url => url.pathname.endsWith('/dashboard/summary')).every(url => !url.searchParams.has('status'))).toBe(true)
  } finally {
    setTimeout(() => {
      Reflect.deleteProperty(URL, 'createObjectURL')
      Reflect.deleteProperty(URL, 'revokeObjectURL')
    }, 1_100)
  }
})
