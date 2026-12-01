import { describe, expect, it, vi } from 'vitest'
import { ApiClient, ApiError } from './client'

const ok = (value: unknown) => Response.json(value)
const denied = () => new Response(null, { status: 401 })
const first = { access_token: 'demo-access-1', refresh_token: 'demo-refresh-1', token_type: 'bearer' }
const next = { access_token: 'demo-access-2', refresh_token: 'demo-refresh-2', token_type: 'bearer' }

function deferred<T>() {
  let resolve!: (value: T) => void
  const promise = new Promise<T>(done => { resolve = done })
  return { promise, resolve }
}

describe('API session', () => {
  it('shares one rotation for concurrent and late 401 responses', async () => {
    const rotation = deferred<Response>()
    const delayed = deferred<Response>()
    const concurrent = deferred<Response>()
    const transport = vi.fn(async (input: string | URL | Request, init?: RequestInit) => {
      const url = String(input)
      if (url.endsWith('/auth/login')) {
        expect(init?.body).toEqual(new URLSearchParams({ username: 'test@example.invalid', password: 'fictif' }))
        return ok(first)
      }
      if (url.endsWith('/auth/refresh')) {
        expect(JSON.parse(String(init?.body))).toEqual({ refresh_token: first.refresh_token })
        return rotation.promise
      }
      if (new Headers(init?.headers).get('Authorization') === 'Bearer ' + first.access_token) {
        if (url.endsWith('/slow')) return delayed.promise
        if (url.endsWith('/second')) return concurrent.promise
        return denied()
      }
      return ok({ url })
    })
    const api = new ApiClient('/api/v1', vi.fn(), transport)
    await api.login('test@example.invalid', 'fictif')
    const requests = [api.request('/first'), api.request('/second'), api.request('/slow')]
    await vi.waitFor(() => expect(transport.mock.calls.filter(([url]) => String(url).endsWith('/auth/refresh'))).toHaveLength(1))
    concurrent.resolve(denied())
    rotation.resolve(ok(next))
    await Promise.all(requests.slice(0, 2))
    delayed.resolve(denied())
    await requests[2]
    expect(transport.mock.calls.filter(([url]) => String(url).endsWith('/auth/refresh'))).toHaveLength(1)
  })

  it('clears the session when rotation has an uncertain result and never replays it', async () => {
    const lost = vi.fn()
    const transport = vi.fn(async (url: string | URL | Request) => {
      if (String(url).endsWith('/auth/login')) return ok(first)
      if (String(url).endsWith('/auth/refresh')) throw new TypeError('connection lost')
      return denied()
    })
    const api = new ApiClient('/api/v1', lost, transport)
    await api.login('test@example.invalid', 'fictif')
    await expect(api.request('/first')).rejects.toMatchObject({ status: 401 })
    await expect(api.request('/second')).rejects.toBeInstanceOf(ApiError)
    expect(lost).toHaveBeenCalledTimes(1)
    expect(transport.mock.calls.filter(([url]) => String(url).endsWith('/auth/refresh'))).toHaveLength(1)
  })

  it('revokes the successor when logout interrupts a rotation', async () => {
    const rotation = deferred<Response>()
    const transport = vi.fn(async (url: string | URL | Request, init?: RequestInit) => {
      if (String(url).endsWith('/auth/login')) return ok(first)
      if (String(url).endsWith('/auth/refresh')) return rotation.promise
      if (String(url).endsWith('/auth/logout')) {
        expect(JSON.parse(String(init?.body))).toEqual({ refresh_token: next.refresh_token })
        return new Response(null, { status: 204 })
      }
      return denied()
    })
    const api = new ApiClient('/api/v1', vi.fn(), transport)
    await api.login('test@example.invalid', 'fictif')
    const result = expect(api.request('/resource')).rejects.toMatchObject({ status: 401 })
    await vi.waitFor(() => expect(transport).toHaveBeenCalledTimes(3))
    const logout = api.logout()
    rotation.resolve(ok(next))
    await logout
    await result
    expect(transport.mock.calls.filter(([url]) => String(url).endsWith('/auth/logout'))).toHaveLength(1)
  })
})
