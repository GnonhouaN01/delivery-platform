import { cleanup, fireEvent, render, screen, waitFor } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { afterEach, beforeEach, expect, it, vi } from 'vitest'
import { AuthProvider, useAuth } from '../auth/AuthProvider'
import type { Proof } from '../api/types'
import { ProofPanel, ProofUpload } from './Proofs'

const now = '2026-12-01T09:00:00Z'
const photo: Proof = { id: 3, delivery_id: 1, type: 'PHOTO', recipient_name: null, content_type: 'image/jpeg',
  size_bytes: 52, has_file: true, created_by_id: 2, created_at: now }
const signature: Proof = { ...photo, id: 4, type: 'SIGNATURE', content_type: 'image/png' }
const recipient: Proof = { ...photo, id: 5, type: 'RECIPIENT_NAME', recipient_name: 'Camille QA', content_type: null, size_bytes: null, has_file: false }
const missing = { ...photo, id: 6, has_file: false }

const objectUrl = vi.fn(() => 'blob:http://localhost/preview')
const revokeUrl = vi.fn()
beforeEach(() => {
  objectUrl.mockClear()
  revokeUrl.mockClear()
  Object.defineProperty(URL, 'createObjectURL', { value: objectUrl, configurable: true })
  Object.defineProperty(URL, 'revokeObjectURL', { value: revokeUrl, configurable: true })
})
afterEach(() => { cleanup(); vi.restoreAllMocks() })

function Panel({ path, upload }: { path: string; upload?: () => void }) {
  const { user, login, error } = useAuth()
  if (!user) return <><button onClick={() => void login('qa@example.invalid', 'fixture-password')}>Connexion</button>{error}</>
  return <><ProofPanel path={path} />{upload && <ProofUpload path={path} completed={upload} />}</>
}

function mount(path: string, file: (url: string, init?: RequestInit) => Response, upload?: () => void) {
  const fetcher = vi.fn(async (input: RequestInfo | URL, init?: RequestInit) => {
    const url = String(input)
    if (url.endsWith('/auth/login')) return Response.json({ access_token: 'fixture-access', refresh_token: 'fixture-refresh', token_type: 'bearer' })
    if (url.endsWith('/auth/me')) return Response.json({ id: 1, role: { code: upload ? 'DRIVER' : 'ADMIN' } })
    if (url.endsWith('/auth/refresh')) return new Response(null, { status: 401 })
    if (url.endsWith('/proofs')) return Response.json([photo, signature, recipient, missing])
    return file(url, init)
  })
  const view = render(<AuthProvider fetcher={fetcher}><Panel path={path} upload={upload} /></AuthProvider>)
  return { fetcher, ...view }
}

it('présente le réceptionnaire, ouvre les images sur demande et télécharge avec le Bearer', async () => {
  const { fetcher, unmount } = mount('/deliveries/1', (url, init) => {
    expect(new Headers(init?.headers).get('Authorization')).toBe('Bearer fixture-access')
    return new Response('image fixture', { headers: { 'Content-Type': url.includes('/4/') ? 'image/png' : 'image/jpeg' } })
  })
  const downloads: string[] = []
  vi.spyOn(HTMLAnchorElement.prototype, 'click').mockImplementation(function (this: HTMLAnchorElement) { downloads.push(this.download) })
  const user = userEvent.setup()
  await user.click(screen.getByRole('button', { name: 'Connexion' }))
  expect(await screen.findByText('Camille QA')).toBeTruthy()
  expect(screen.getByText('Fichier indisponible.')).toBeTruthy()
  expect(fetcher.mock.calls.some(([url]) => String(url).endsWith('/file'))).toBe(false)
  await user.click(screen.getByRole('button', { name: /Afficher la photo/ }))
  expect(await screen.findByRole('img', { name: 'Photo de livraison' })).toBeTruthy()
  await user.click(screen.getByRole('button', { name: /Masquer l’aperçu/ }))
  expect(revokeUrl).toHaveBeenCalledWith('blob:http://localhost/preview')
  await user.click(screen.getByRole('button', { name: /Afficher la signature/ }))
  expect(await screen.findByRole('img', { name: 'Signature de livraison' })).toBeTruthy()
  await user.click(screen.getByRole('button', { name: /Télécharger signature/ }))
  await waitFor(() => expect(downloads).toEqual(['signature-4.png']))
  unmount()
  expect(revokeUrl).toHaveBeenCalledTimes(2)
})

it.each([
  [403, 'Vous n’avez pas accès à cette opération.'],
  [404, 'Ce fichier de preuve est indisponible.'],
] as const)('affiche le refus %s au niveau de la preuve', async (status, message) => {
  mount('/deliveries/1', () => new Response(null, { status }))
  const user = userEvent.setup()
  await user.click(screen.getByRole('button', { name: 'Connexion' }))
  await user.click(await screen.findByRole('button', { name: /Afficher la photo/ }))
  expect(await screen.findByRole('alert')).toHaveProperty('textContent', message)
  expect(objectUrl).not.toHaveBeenCalled()
  expect(screen.getByText('Camille QA')).toBeTruthy()
})

it('efface l’aperçu privé si le renouvellement après un 401 échoue', async () => {
  const { fetcher } = mount('/missions/1', url => url.endsWith('/3/file')
    ? new Response('image fixture', { headers: { 'Content-Type': 'image/jpeg' } })
    : new Response(null, { status: 401 }))
  const user = userEvent.setup()
  await user.click(screen.getByRole('button', { name: 'Connexion' }))
  await user.click(await screen.findByRole('button', { name: /Afficher la photo/ }))
  expect(await screen.findByRole('img')).toBeTruthy()
  await user.click(screen.getByRole('button', { name: /Afficher la signature/ }))
  expect(await screen.findByText('Votre session a expiré. Connectez-vous à nouveau.')).toBeTruthy()
  expect(screen.queryByRole('img')).toBeNull()
  expect(revokeUrl).toHaveBeenCalled()
  expect(fetcher.mock.calls.filter(([url]) => String(url).endsWith('/auth/refresh'))).toHaveLength(1)
})

it('envoie la photo du chauffeur sur la route multipart de sa mission', async () => {
  const done = vi.fn()
  const { fetcher } = mount('/missions/1', (url, init) => {
    expect(url).toBe('/api/v1/missions/1/proofs/upload')
    expect(init?.method).toBe('POST')
    expect(new Headers(init?.headers).has('content-type')).toBe(false)
    const body = init?.body as FormData
    expect(body.get('type')).toBe('PHOTO')
    expect((body.get('file') as File).name).toBe('photo.png')
    return Response.json(photo, { status: 201 })
  }, done)
  const user = userEvent.setup()
  await user.click(screen.getByRole('button', { name: 'Connexion' }))
  const field = await screen.findByLabelText<HTMLInputElement>('Fichier de preuve')
  await user.upload(field, new File(['fixture'], 'photo.png', { type: 'image/png' }))
  // jsdom ne tient pas compte du FileList simulé dans sa validation native.
  fireEvent.submit(field.form!)
  await waitFor(() => expect(done).toHaveBeenCalledOnce())
  expect(fetcher.mock.calls.some(([url]) => String(url).endsWith('/proofs/upload'))).toBe(true)
})
