import { cleanup, fireEvent, render, screen, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { MemoryRouter } from 'react-router-dom'
import { afterEach, describe, expect, it, vi } from 'vitest'
import { App } from './App'
import { demoRequest, demoUser } from './api/demo'
import { AuthProvider } from './auth/AuthProvider'

afterEach(cleanup)

function open(path: string, fetcher?: typeof fetch) {
  render(<MemoryRouter initialEntries={[path]}><AuthProvider apiBase="/api/v1" fetcher={fetcher}><App /></AuthProvider></MemoryRouter>)
  return userEvent.setup()
}

async function fillLogin(user: ReturnType<typeof userEvent.setup>) {
  await user.type(screen.getByLabelText('Adresse e-mail'), 'test@example.invalid')
  await user.type(screen.getByLabelText('Mot de passe', { selector: 'input' }), 'mot-de-passe-fictif')
  await user.click(screen.getByRole('button', { name: 'Se connecter' }))
}

describe('application web', () => {
  it('creates a demo customer and address, validates the route, then creates and assigns a delivery without HTTP', async () => {
    const fetcher = vi.fn<typeof fetch>()
    const user = open('/clients', fetcher)
    await user.click(await screen.findByRole('button', { name: /Explorer la démonstration/ }))
    const nav = screen.getByRole('navigation', { name: 'Navigation principale' })
    await user.click(within(nav).getByRole('link', { name: 'Clients' }))
    fireEvent.change(screen.getByLabelText('Nom', { exact: true }), { target: { value: 'Client recette' } })
    fireEvent.change(screen.getByLabelText('Téléphone'), { target: { value: '+2250102030405' } })
    await user.click(screen.getByRole('button', { name: 'Créer le client' }))
    await user.click(await screen.findByRole('link', { name: 'Adresses de Client recette' }))
    fireEvent.change(screen.getByLabelText('Libellé'), { target: { value: 'Boutique recette' } })
    fireEvent.change(screen.getByLabelText('Adresse', { exact: true }), { target: { value: '11 avenue de Recette' } })
    await user.click(screen.getByRole('button', { name: 'Créer l’adresse' }))
    expect(await screen.findByText('Adresse créée.')).toBeTruthy()
    await user.click(screen.getByRole('link', { name: 'Nouvelle livraison' }))
    const pickup = await screen.findByLabelText('Adresse de départ')
    const destination = screen.getByLabelText('Adresse de destination')
    await user.selectOptions(pickup, '1')
    await user.selectOptions(destination, '1')
    fireEvent.change(screen.getByLabelText(/Date souhaitée/), { target: { value: '2030-01-01T10:00' } })
    await user.click(screen.getByRole('button', { name: 'Créer la livraison' }))
    expect((await screen.findByRole('alert')).textContent).toContain('doivent être distincts')
    await user.selectOptions(destination, within(destination).getByRole('option', { name: /Boutique recette/ }))
    await user.click(screen.getByRole('button', { name: 'Créer la livraison' }))
    expect(await screen.findByText('Livraison créée.')).toBeTruthy()
    await user.click(await screen.findByRole('link', { name: 'Modifier' }))
    fireEvent.change(await screen.findByLabelText(/Consignes/), { target: { value: 'Sonner au portail' } })
    await user.click(screen.getByRole('button', { name: 'Enregistrer les modifications' }))
    expect(await screen.findByText('Livraison modifiée.')).toBeTruthy()
    expect(await screen.findByText('Sonner au portail')).toBeTruthy()
    await user.selectOptions(await screen.findByLabelText('Chauffeur disponible'), '1')
    await user.selectOptions(await screen.findByLabelText('Véhicule disponible'), '1')
    await user.click(screen.getByRole('button', { name: 'Affecter la livraison' }))
    expect(await screen.findByText('Livraison affectée.')).toBeTruthy()
    const reference = screen.getByRole('heading', { level: 1 }).textContent!
    await user.click(within(nav).getByRole('link', { name: 'Affectations' }))
    await user.click(await screen.findByRole('link', { name: reference }))
    expect(await screen.findByRole('heading', { name: reference })).toBeTruthy()
    expect(fetcher).not.toHaveBeenCalled()
  })

  it.each([409, 422])('handles HTTP %s on customer creation without repeating the write', async status => {
    const fetcher = vi.fn(async (input: string | URL | Request, init?: RequestInit) => {
      const url = String(input)
      if (url.endsWith('/auth/login')) return Response.json({ access_token: 'example', refresh_token: 'example-refresh', token_type: 'bearer' })
      if (url.endsWith('/auth/me')) return Response.json(demoUser)
      if (init?.method === 'POST') return Response.json({ detail: 'internal@example.invalid' }, { status })
      return Response.json({ items: [], total: 0, limit: 20, offset: 0 })
    })
    const user = open('/clients', fetcher)
    await fillLogin(user)
    expect(await screen.findByText('Aucun client à afficher.')).toBeTruthy()
    await user.type(screen.getByLabelText('Nom', { exact: true }), 'Client recette')
    await user.type(screen.getByLabelText('Téléphone'), '0102030405')
    await user.click(screen.getByRole('button', { name: 'Créer le client' }))
    expect((await screen.findByRole('alert')).textContent).not.toContain('internal@example.invalid')
    expect(fetcher.mock.calls.filter(([url, init]) => String(url).endsWith('/customers') && init?.method === 'POST')).toHaveLength(1)
    expect(screen.getByLabelText('Nom', { exact: true })).toHaveProperty('value', 'Client recette')
  })

  it('redirects a driver to their missions and protects customer routes', async () => {
    const fetcher = vi.fn(async (input: string | URL | Request, _init?: RequestInit) => {
      const url = String(input)
      if (url.endsWith('/auth/login')) return Response.json({ access_token: 'example', refresh_token: 'example-refresh', token_type: 'bearer' })
      if (url.endsWith('/auth/me')) return Response.json({ ...demoUser, role: { code: 'DRIVER', libelle: 'Chauffeur' } })
      return Response.json({ items: [], total: 0, limit: 20, offset: 0 })
    })
    const user = open('/clients', fetcher)
    await fillLogin(user)
    expect(await screen.findByText('Les fonctions de gestion sont réservées au personnel.')).toBeTruthy()
    await user.click(within(screen.getByRole('navigation', { name: 'Navigation principale' })).getByRole('link', { name: 'Mes missions' }))
    expect(await screen.findByRole('heading', { name: 'Mes missions', level: 1 })).toBeTruthy()
    expect(fetcher.mock.calls.some(([url]) => String(url).includes('/customers'))).toBe(false)
    expect(fetcher.mock.calls.some(([url]) => String(url).includes('/missions?'))).toBe(true)
  })

  it('lets a driver start their mission and submit a recipient proof using the mission routes', async () => {
    const sample = await demoRequest<{ items: Array<object> }>('/deliveries?limit=1')
    const proof = { id: 1, delivery_id: 1, type: 'RECIPIENT_NAME', recipient_name: 'Réception QA', content_type: null,
      size_bytes: null, has_file: false, created_by_id: 1, created_at: new Date().toISOString() }
    let status = 'AFFECTEE'
    let proofs: typeof proof[] = []
    const fetcher = vi.fn(async (input: string | URL | Request, init?: RequestInit) => {
      const pathname = new URL(String(input), 'https://app.invalid').pathname
      if (pathname.endsWith('/auth/login')) return Response.json({ access_token: 'example', refresh_token: 'example-refresh', token_type: 'bearer' })
      if (pathname.endsWith('/auth/me')) return Response.json({ ...demoUser, role: { code: 'DRIVER', libelle: 'Chauffeur' } })
      if (pathname.endsWith('/start') && init?.method === 'POST') status = 'EN_COURS'
      if (pathname.endsWith('/proofs')) {
        if (init?.method === 'POST') {
          expect(JSON.parse(String(init.body))).toEqual({ type: 'RECIPIENT_NAME', recipient_name: 'Réception QA' })
          proofs = [proof]
          return Response.json(proof, { status: 201 })
        }
        return Response.json(proofs)
      }
      return Response.json({ ...sample.items[0], status, vehicle: { id: 1, immatriculation: 'AB 024 CI' } })
    })
    const user = open('/missions/1', fetcher)
    await fillLogin(user)
    expect(screen.queryByRole('button', { name: 'Confirmer la livraison' })).toBeNull()
    await user.click(await screen.findByRole('button', { name: 'Confirmer le démarrage' }))
    await user.type(await screen.findByLabelText('Nom du réceptionnaire'), 'Réception QA')
    await user.click(screen.getByRole('button', { name: 'Enregistrer la preuve' }))
    expect(await screen.findByText('Preuve enregistrée.')).toBeTruthy()
    expect(await screen.findByText('Réception QA')).toBeTruthy()
  })

  it('protects the deliveries route before login', async () => {
    const fetcher = vi.fn<typeof fetch>()
    open('/livraisons', fetcher)
    expect(await screen.findByRole('heading', { name: 'Connexion' })).toBeTruthy()
    expect(screen.queryByRole('table')).toBeNull()
    expect(fetcher).not.toHaveBeenCalled()
  })

  it('reports an invalid login', async () => {
    const fetcher = vi.fn(async () => new Response(null, { status: 401 }))
    const user = open('/livraisons', fetcher)
    await fillLogin(user)
    expect(await screen.findByRole('alert')).toHaveProperty('textContent', 'Identifiants incorrects ou session expirée.')
  })

  it('loads and filters real API-shaped data, paginates and opens a detail', async () => {
    const sample = await demoRequest<{ items: { id: number; reference: string }[] }>('/deliveries?limit=1')
    const item = { ...sample.items[0]!, reference: 'LIV-1000001' }
    const fetcher = vi.fn(async (input: string | URL | Request, init?: RequestInit) => {
      const url = new URL(String(input), 'https://app.invalid')
      if (url.pathname.endsWith('/auth/login')) return Response.json({ access_token: 'demo-access', refresh_token: 'demo-refresh', token_type: 'bearer' })
      expect(new Headers(init?.headers).get('Authorization')).toBe('Bearer demo-access')
      if (url.pathname.endsWith('/auth/me')) return Response.json(demoUser)
      if (/\/(history|proofs)$/.test(url.pathname)) return Response.json([])
      if (url.pathname.endsWith('/deliveries/' + item.id)) return Response.json(item)
      const offset = Number(url.searchParams.get('offset'))
      const total = url.searchParams.has('q') ? 1 : 9
      return Response.json({ items: [item], total, limit: 8, offset })
    })
    const user = open('/livraisons', fetcher)
    await fillLogin(user)
    expect(await screen.findByRole('heading', { level: 1, name: 'Livraisons' })).toBeTruthy()
    await screen.findByRole('link', { name: 'LIV-1000001' })
    await user.click(screen.getByRole('button', { name: 'Page suivante' }))
    expect(await screen.findByText('Page 2')).toBeTruthy()
    expect(fetcher.mock.calls.some(([url]) => String(url).includes('offset=8'))).toBe(true)
    await user.selectOptions(screen.getByLabelText('Filtrer par statut'), 'LIVREE')
    await user.type(screen.getByRole('textbox', { name: 'Rechercher par référence ou client' }), 'LIV-1000001')
    expect(await screen.findByText('1 livraison(s)')).toBeTruthy()
    expect(fetcher.mock.calls.some(([url]) => String(url).includes('q=LIV-1000001') && String(url).includes('status=LIVREE'))).toBe(true)
    await user.click(await screen.findByRole('link', { name: 'LIV-1000001' }))
    expect(await screen.findByRole('heading', { name: 'LIV-1000001' })).toBeTruthy()
  })

  it('shows a 403 and can retry an empty deliveries response', async () => {
    let attempts = 0
    const fetcher = vi.fn(async (input: string | URL | Request) => {
      const url = String(input)
      if (url.endsWith('/auth/login')) return Response.json({ access_token: 'demo-access', refresh_token: 'demo-refresh', token_type: 'bearer' })
      if (url.endsWith('/auth/me')) return Response.json(demoUser)
      if (!url.includes('/deliveries?')) return Response.json({ items: [], unread_count: 0 })
      if (++attempts === 1) return new Response(null, { status: 403 })
      return Response.json({ items: [], total: 0, limit: 8, offset: 0 })
    })
    const user = open('/livraisons', fetcher)
    await fillLogin(user)
    expect((await screen.findByRole('alert')).textContent).toContain('Vous n’avez pas accès à cette opération.')
    await user.click(screen.getByRole('button', { name: /Réessayer/ }))
    expect(await screen.findByText('Aucune livraison à afficher.')).toBeTruthy()
  })

  it('opens the labelled demo dashboard, navigates and logs out', async () => {
    const user = open('/livraisons')
    await screen.findByRole('heading', { name: 'Connexion' })
    await user.click(screen.getByRole('button', { name: /Explorer la démonstration/ }))
    expect(await screen.findByRole('heading', { name: 'Activité des livraisons' })).toBeTruthy()
    expect(screen.getByText('Démonstration')).toBeTruthy()
    expect(screen.getByRole('group', { name: /Nombre de livraisons/ })).toBeTruthy()
    const nav = screen.getByRole('navigation', { name: 'Navigation principale' })
    await user.click(within(nav).getByRole('link', { name: 'Suivi en direct' }))
    expect(await screen.findByRole('heading', { name: 'Suivi en direct', level: 1 })).toBeTruthy()
    expect(await screen.findByText(/aucune position simulée/)).toBeTruthy()
    await user.click(screen.getByText('Aïcha Traoré'))
    await user.click(screen.getByRole('button', { name: 'Se déconnecter' }))
    expect(await screen.findByRole('heading', { name: 'Connexion' })).toBeTruthy()
  })
})
