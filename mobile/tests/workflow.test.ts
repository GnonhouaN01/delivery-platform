import assert from 'node:assert/strict'
import { test } from 'node:test'
import { ApiError, DriverApi, errorMessage } from '../src/api/client'
import { apiBase } from '../src/api/config'
import type { LocationPoint, Proof } from '../src/domain/types'
import { acceptedImage, meetsProofRule, missionActions, validateLogin } from '../src/domain/workflow'
import { startLocationSender } from '../src/gps/sender'

const origin = 'https://fixture.example.invalid/api/v1'
const profile = { id: 2, nom: 'Chauffeur QA', is_active: true, email: 'driver@example.test', role: { code: 'DRIVER', libelle: 'Chauffeur' } }
const tokens = (access: string, refresh: string) => ({ access_token: access, refresh_token: refresh, token_type: 'bearer' })
const noContent = () => new Response(null, { status: 204 })
const forbidden = (status: number) => new Response(null, { status })
const tick = () => new Promise<void>(resolve => setImmediate(resolve))

function fixture(handle: (url: string, init: RequestInit) => Promise<Response> | Response, saved: string | null = null) {
  let refresh = saved
  let lost = 0
  const storage = {
    read: async () => refresh,
    write: async (value: string) => { refresh = value },
    clear: async () => { refresh = null },
  }
  const transport: typeof fetch = async (url, init = {}) => {
    assert.ok(String(url).startsWith(origin))
    return handle(String(url).slice(origin.length), init)
  }
  const api = new DriverApi(origin, storage, () => { lost++ }, transport, file => {
    const multipart = new FormData()
    multipart.append('type', file.type)
    multipart.append('file', new Blob(['fixture'], { type: file.mime }), 'test-image')
    return multipart
  })
  return { api, saved: () => refresh, lost: () => lost }
}

test('valide la connexion et limite HTTP au réseau interne de l’émulateur en développement', () => {
  assert.equal(validateLogin('not-an-email', 'x'), 'Saisissez une adresse e-mail valide.')
  assert.equal(validateLogin('driver@example.test', ''), 'Saisissez votre mot de passe.')
  assert.equal(validateLogin(' driver@example.test ', 'x'), undefined)
  assert.equal(apiBase(undefined, true), 'http://10.0.2.2:8000/api/v1')
  assert.equal(apiBase(origin + '/', false), origin)
  assert.throws(() => apiBase('http://127.0.0.1:8000/api/v1', true))
  assert.throws(() => apiBase('http://10.0.2.2:8000/api/v1', false))
})

test('protège les routes, vérifie le rôle, récupère le profil et révoque à la déconnexion', async () => {
  const f = fixture((url, init) => {
    if (url === '/auth/login') {
      assert.match(new Headers(init.headers).get('Content-Type')!, /urlencoded/)
      assert.equal(new URLSearchParams(init.body as string).get('username'), 'driver@example.test')
      return Response.json(tokens('a1', 'r1'))
    }
    if (url === '/auth/me') {
      assert.equal(new Headers(init.headers).get('Authorization'), 'Bearer a1')
      return Response.json(profile)
    }
    if (url === '/auth/logout') {
      assert.deepEqual(JSON.parse(init.body as string), { refresh_token: 'r1' })
      return noContent()
    }
    throw new Error('unexpected request')
  })
  await assert.rejects(f.api.missions(), (e: ApiError) => e.status === 401)
  assert.deepEqual(await f.api.login(' driver@example.test ', 'fixture-password'), profile)
  assert.equal(f.saved(), 'r1')
  await f.api.logout()
  assert.equal(f.saved(), null)
  await assert.rejects(f.api.missions(), (e: ApiError) => e.status === 401)
})

test('refuse un gestionnaire et ne restaure aucun jeton conservé après le refus', async () => {
  const f = fixture(url => url === '/auth/login' ? Response.json(tokens('a1', 'r1'))
    : url === '/auth/me' ? Response.json({ ...profile, role: { code: 'MANAGER' } }) : noContent())
  await assert.rejects(f.api.login('driver@example.test', 'fixture-password'), (e: ApiError) => e.status === 403)
  assert.equal(f.saved(), null)
})

test('restaure via rotation puis partage une seule rotation entre trois requêtes 401', async () => {
  let rotations = 0
  const sent: string[] = []
  const f = fixture(async (url, init) => {
    if (url === '/auth/refresh') {
      const previous = JSON.parse(init.body as string).refresh_token
      sent.push(previous)
      assert.equal(f.saved(), null)
      const next = ++rotations
      await tick()
      return Response.json(tokens('a' + next, 'r' + next))
    }
    if (url === '/auth/me') return Response.json(profile)
    if (new Headers(init.headers).get('Authorization') === 'Bearer a1') return forbidden(401)
    return Response.json({ items: [], offset: 0, limit: 20, total: 0 })
  }, 'saved-on-device')
  assert.equal((await f.api.restore())?.id, 2)
  await Promise.all([f.api.missions(), f.api.missions(20), f.api.missions(40)])
  assert.deepEqual(sent, ['saved-on-device', 'r1'])
  assert.equal(f.saved(), 'r2')
})

test('une panne pendant la rotation efface le jeton et impose la reconnexion', async () => {
  let refreshCalls = 0
  const f = fixture(url => {
    if (url === '/auth/refresh') { refreshCalls++; throw new Error('network down') }
    throw new Error('unexpected request')
  }, 'saved-on-device')
  await assert.rejects(f.api.restore(), (e: ApiError) => e.status === 401)
  assert.equal(await f.api.restore(), null)
  assert.equal(refreshCalls, 1)
  assert.equal(f.lost(), 1)
  assert.equal(f.saved(), null)
})

test('une réponse 401 tardive ne consomme pas un deuxième jeton même si le JWT d’accès reste identique', async () => {
  let late: (response: Response) => void = () => {}
  const delayed = new Promise<Response>(resolve => { late = resolve })
  let initial = 0
  let rotations = 0
  const f = fixture(url => {
    if (url === '/auth/login') return Response.json(tokens('unchanged', 'r1'))
    if (url === '/auth/me') return Response.json(profile)
    if (url === '/auth/refresh') {
      rotations++
      return Response.json(tokens('unchanged', 'r2'))
    }
    initial++
    if (initial === 1) return forbidden(401)
    if (initial === 2) return delayed
    return Response.json({ total: 0, items: [], limit: 20, offset: 0 })
  })
  await f.api.login(profile.email, 'fixture-password')
  const fast = f.api.missions()
  const slow = f.api.missions(20)
  await fast
  late(forbidden(401))
  await slow
  assert.equal(rotations, 1)
  assert.equal(f.saved(), 'r2')
})

test('la déconnexion pendant une rotation révoque le successeur et refuse le résultat en cours', async () => {
  let complete: (value: Response) => void = () => {}
  let rotating: () => void = () => {}
  const began = new Promise<void>(resolve => { rotating = resolve })
  const response = new Promise<Response>(resolve => { complete = resolve })
  const f = fixture((url, init) => {
    if (url === '/auth/login') return Response.json(tokens('a1', 'r1'))
    if (url === '/auth/me') return Response.json(profile)
    if (url === '/auth/refresh') { rotating(); return response }
    if (url === '/auth/logout') {
      assert.deepEqual(JSON.parse(init.body as string), { refresh_token: 'r2' })
      return noContent()
    }
    return forbidden(401)
  })
  await f.api.login(profile.email, 'fixture-password')
  const request = assert.rejects(f.api.missions(), (e: ApiError) => e.status === 401)
  await began
  const logout = f.api.logout()
  complete(Response.json(tokens('a2', 'r2')))
  await Promise.all([request, logout])
  assert.equal(f.saved(), null)
})

test('récupère les missions et applique démarrage, preuve, fichier multipart et clôture via FastAPI', async () => {
  const paths: string[] = []
  const fileForms: string[] = []
  const f = fixture((url, init) => {
    if (url === '/auth/login') return Response.json(tokens('a1', 'r1'))
    if (url === '/auth/me') return Response.json(profile)
    paths.push(url)
    if (url.startsWith('/missions?')) {
      assert.equal(init.cache, undefined)
      assert.equal(new Headers(init.headers).get('Cache-Control'), 'no-store')
    }
    if (url.endsWith('/proofs/upload')) {
      assert.equal(new Headers(init.headers).has('Content-Type'), false)
      assert.equal(init.method, 'POST')
      const data = init.body as FormData
      const kind = String(data.get('type'))
      fileForms.push(kind)
      assert.ok(data.get('file') instanceof Blob)
      return Response.json({ id: 8, type: kind }, { status: 201 })
    }
    if (url.endsWith('/proofs') && init.method === 'POST') {
      assert.deepEqual(JSON.parse(init.body as string), { type: 'RECIPIENT_NAME', recipient_name: 'Camille QA' })
    }
    if (url.endsWith('/fail')) assert.deepEqual(JSON.parse(init.body as string), { motif: 'Client absent' })
    const status = url.endsWith('/start') ? 'EN_COURS' : url.endsWith('/complete') ? 'LIVREE' : url.endsWith('/fail') ? 'ECHEC' : 'AFFECTEE'
    return Response.json(url.includes('?') ? { items: [{ id: 42, status }], limit: 20, offset: 20, total: 21 } : { id: 42, status })
  })
  await f.api.login(profile.email, 'fixture-password')
  const page = await f.api.missions(20)
  assert.equal(page.items[0]?.id, 42)
  assert.deepEqual(missionActions((await f.api.mission(42)).status), { start: true, active: false })
  assert.equal((await f.api.transition(42, 'start')).status, 'EN_COURS')
  await f.api.saveRecipient(42, 'Camille QA')
  assert.deepEqual(await f.api.upload(42, { type: 'PHOTO', mime: 'image/jpeg', uri: 'file:///camera.jpg' }),
    { status: 'confirmed', proof: { id: 8, type: 'PHOTO' } })
  assert.deepEqual(await f.api.upload(42, { type: 'SIGNATURE', mime: 'image/png', uri: 'file:///sign.png' }),
    { status: 'confirmed', proof: { id: 8, type: 'SIGNATURE' } })
  assert.equal((await f.api.transition(42, 'complete')).status, 'LIVREE')
  assert.equal((await f.api.transition(43, 'fail', 'Client absent')).status, 'ECHEC')
  assert.deepEqual(fileForms, ['PHOTO', 'SIGNATURE'])
  assert.deepEqual(paths, ['/missions?limit=20&offset=20', '/missions/42', '/missions/42/start',
    '/missions/42/proofs', '/missions/42/proofs/upload', '/missions/42/proofs/upload',
    '/missions/42/complete', '/missions/43/fail'])
})

const photo = { type: 'PHOTO', mime: 'image/jpeg', uri: 'file:///camera.jpg' } as const

test('une réponse de preuve perdue déclenche uniquement la lecture des preuves', async () => {
  for (const interrupted of [
    () => { throw new TypeError('Network request failed') },
    () => new Response('{"id":', { status: 201 }),
  ]) {
    const paths: string[] = []
    const saved = [{ id: 1, type: 'PHOTO' }]
    const f = fixture((path, init) => {
      if (path === '/auth/login') return Response.json(tokens('a1', 'r1'))
      if (path === '/auth/me') return Response.json(profile)
      paths.push((init.method ?? 'GET') + ' ' + path)
      if (path.endsWith('/upload')) return interrupted()
      return Response.json(saved)
    })
    await f.api.login(profile.email, 'fixture-password')
    assert.deepEqual(await f.api.upload(42, photo), { status: 'uncertain', proofs: saved })
    assert.deepEqual(paths, ['POST /missions/42/proofs/upload', 'GET /missions/42/proofs'])
  }
})

test('conserve le refus métier et indique un résultat incertain si la vérification échoue', async () => {
  const paths: string[] = []
  let status = 409
  const f = fixture(path => {
    if (path === '/auth/login') return Response.json(tokens('a1', 'r1'))
    if (path === '/auth/me') return Response.json(profile)
    paths.push(path)
    return forbidden(path.endsWith('/upload') ? status : 503)
  })
  await f.api.login(profile.email, 'fixture-password')
  await assert.rejects(f.api.upload(42, photo), (error: ApiError) => error.status === 409)
  assert.deepEqual(paths, ['/missions/42/proofs/upload'])
  status = 504
  assert.deepEqual(await f.api.upload(42, photo), { status: 'uncertain', proofs: null })
  assert.deepEqual(paths.slice(1), ['/missions/42/proofs/upload', '/missions/42/proofs'])
})

test('partage la rotation entre un envoi refusé faute de session et une lecture', async () => {
  let rotations = 0
  const uploads: string[] = []
  const f = fixture(async (path, init) => {
    if (path === '/auth/login') return Response.json(tokens('a1', 'r1'))
    if (path === '/auth/me') return Response.json(profile)
    if (path === '/auth/refresh') {
      rotations++
      await tick()
      return Response.json(tokens('a2', 'r2'))
    }
    const auth = new Headers(init.headers).get('Authorization')!
    if (path.endsWith('/upload')) uploads.push(auth)
    if (auth === 'Bearer a1') return forbidden(401)
    return path.endsWith('/upload') ? Response.json({ id: 1 }, { status: 201 }) : Response.json([])
  })
  await f.api.login(profile.email, 'fixture-password')
  const [upload] = await Promise.all([f.api.upload(42, photo), f.api.proofs(42)])
  assert.equal(upload.status, 'confirmed')
  assert.equal(rotations, 1)
  assert.deepEqual(uploads, ['Bearer a1', 'Bearer a2'])
})

test('respecte la preuve nécessaire à la clôture et les formats d’image distincts', () => {
  assert.equal(meetsProofRule([{ type: 'PHOTO' } as Proof]), false)
  assert.equal(meetsProofRule([{ type: 'SIGNATURE' } as Proof]), true)
  assert.equal(meetsProofRule([{ type: 'RECIPIENT_NAME' } as Proof]), true)
  assert.equal(acceptedImage('PHOTO', 'image/jpeg'), true)
  assert.equal(acceptedImage('SIGNATURE', 'image/jpeg'), false)
  assert.equal(acceptedImage('SIGNATURE', 'image/png'), true)
})

test('n’actualise pas une mission quand l’API refuse l’accès ou tombe en panne', async () => {
  const f = fixture(url => {
    if (url === '/auth/login') return Response.json(tokens('a1', 'r1'))
    if (url === '/auth/me') return Response.json(profile)
    if (url.endsWith('/start')) return forbidden(403)
    throw new TypeError('Network request failed')
  })
  await f.api.login(profile.email, 'fixture-password')
  await assert.rejects(f.api.transition(42, 'start'), (e: ApiError) => e.status === 403 && /autorisé/.test(errorMessage(e)))
  await assert.rejects(f.api.missions(), (e: Error) => /réseau/.test(errorMessage(e)))
  assert.equal(f.saved(), 'r1')
})

test('GPS envoie un UUID horodaté, réutilise le même événement lors d’un résultat incertain et respecte la cadence', async () => {
  let now = 20_000
  const calls: string[] = []
  let abort: AbortSignal | undefined
  let pendingFailures = 0
  const f = fixture((url, init) => {
    if (url === '/auth/login') return Response.json(tokens('a1', 'r1'))
    if (url === '/auth/me') return Response.json(profile)
    assert.equal(url, '/locations')
    const points = JSON.parse(init.body as string).points as LocationPoint[]
    calls.push(points[0]!.client_event_id)
    assert.deepEqual(points[0], { ...point, client_event_id: points[0]!.client_event_id })
    abort = init.signal!
    if (calls.length === 1) throw new TypeError('offline')
    return Response.json({ accepted: 1, duplicates: 0, rejected: [], send_interval_seconds: 25 })
  })
  const point: LocationPoint = {
    client_event_id: '443c89c6-674f-49cb-a3c8-2c77db10ab08',
    latitude: 5.38, longitude: -4.02, accuracy_m: 8, recorded_at: '2026-12-01T10:00:00.000Z',
  }
  const another = { ...point, client_event_id: '08625de8-72c4-44c8-a85d-5ab1cb81908a' }
  await f.api.login(profile.email, 'fixture-password')
  const sender = startLocationSender({ now: () => now, send: (points, signal) => f.api.sendLocations(points, signal),
    onResult: result => assert.equal(result.accepted, 1), onError: () => { pendingFailures++ } })
  sender.offer(point)
  await tick()
  sender.offer(another)
  assert.equal(calls.length, 1)
  now += 15_000
  sender.offer(another)
  await tick()
  assert.deepEqual(calls, [point.client_event_id, point.client_event_id])
  assert.equal(pendingFailures, 1)
  now += 24_999
  sender.offer(another)
  assert.equal(calls.length, 2)
  now++
  sender.offer(another)
  sender.stop()
  assert.equal(abort?.aborted, true)
  await tick()
  sender.offer(another)
  assert.deepEqual(calls, [point.client_event_id, point.client_event_id, another.client_event_id])
})
