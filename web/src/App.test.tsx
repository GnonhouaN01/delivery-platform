import { cleanup, render, screen, within } from '@testing-library/react'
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
    await user.click(within(nav).getByRole('link', { name: 'Affectations' }))
    expect(await screen.findByText('Page en préparation')).toBeTruthy()
    await user.click(screen.getByText('Aïcha Traoré'))
    await user.click(screen.getByRole('button', { name: 'Se déconnecter' }))
    expect(await screen.findByRole('heading', { name: 'Connexion' })).toBeTruthy()
  })
})
