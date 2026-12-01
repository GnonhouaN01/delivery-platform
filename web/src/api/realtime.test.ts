import { afterEach, describe, expect, it, vi } from 'vitest'
import { connectFleet, fleetSocketUrl, isStale, timedPosition, type FleetEvent } from './realtime'
import { ApiError } from './client'
import type { FleetPosition } from './supervision'
import type { Transport } from './types'

class Socket {
  static readonly OPEN = 1
  static members: Socket[] = []
  readyState = Socket.OPEN
  onmessage?: (event: { data: string }) => void
  onclose?: (event: { code: number }) => void
  send = vi.fn()
  close = vi.fn(() => this.onclose?.({ code: 1000 }))
  constructor(readonly url: URL) { Socket.members.push(this) }
  emit(data: object | string) { this.onmessage?.({ data: typeof data === 'string' ? data : JSON.stringify(data) }) }
}

afterEach(() => {
  vi.useRealTimers()
  vi.unstubAllGlobals()
  Socket.members = []
})

describe('WebSocket de flotte', () => {
  it('construit les URL ws et wss à partir de la base HTTP, même sur une route imbriquée', () => {
    expect(fleetSocketUrl('/api/v1/', 'http://localhost:5173/missions/2').href).toBe('ws://localhost:5173/api/v1/ws/fleet')
    expect(fleetSocketUrl('api/v1', 'https://example.invalid/suivi').href).toBe('wss://example.invalid/api/v1/ws/fleet')
    expect(fleetSocketUrl('https://api.example.invalid/v1', 'https://example.invalid').href).toBe('wss://api.example.invalid/v1/ws/fleet')
    expect(() => fleetSocketUrl('https://test:test@api.example.invalid/v1', 'https://example.invalid')).toThrow()
  })

  it('utilise un nouveau ticket après coupure, reçoit le snapshot et arrête la reconnexion au démontage', async () => {
    vi.useFakeTimers()
    vi.stubGlobal('WebSocket', Socket)
    const request = vi.fn().mockResolvedValueOnce({ ticket: 'fixture-one' }).mockResolvedValueOnce({ ticket: 'fixture-two' })
    const states: string[] = []
    const events: FleetEvent[] = []
    const close = connectFleet({ base: 'https://example.invalid/api/v1/', request: request as Transport,
      onState: state => states.push(state), onEvent: event => events.push(event) })
    await vi.advanceTimersByTimeAsync(0)
    expect(request).toHaveBeenCalledWith('/ws/ticket', expect.objectContaining({ method: 'POST' }))
    const first = Socket.members[0]!
    expect(first.url.toString()).toBe('wss://example.invalid/api/v1/ws/fleet?ticket=fixture-one')
    first.emit('invalid JSON')
    first.emit({ type: 'snapshot', data: { generated_at: '2026-12-01T08:00:00Z', stale_after_seconds: 60, items: [] } })
    first.emit({ type: 'notification', data: { id: 7, message: 'personnel' } })
    expect(states).toEqual(['connecting', 'live'])
    expect(events.map(event => event.type)).toEqual(['snapshot', 'notification'])
    expect(events[1]).toEqual({ type: 'notification' })
    await vi.advanceTimersByTimeAsync(20_000)
    expect(first.send).toHaveBeenCalledWith('ping')
    first.emit('pong')
    first.onclose?.({ code: 4000 })
    await vi.advanceTimersByTimeAsync(999)
    expect(Socket.members).toHaveLength(1)
    await vi.advanceTimersByTimeAsync(1)
    expect(Socket.members[1]?.url.searchParams.get('ticket')).toBe('fixture-two')
    close()
    await vi.advanceTimersByTimeAsync(60_000)
    expect(request).toHaveBeenCalledTimes(2)
    expect(Socket.members[1]!.close).toHaveBeenCalledTimes(1)
  })

  it('arrête la reconnexion après un refus explicite', async () => {
    vi.useFakeTimers()
    vi.stubGlobal('WebSocket', Socket)
    const request = vi.fn().mockRejectedValue(new ApiError(403, 'Forbidden'))
    const states: string[] = []
    const close = connectFleet({ base: '/api/v1', request: request as Transport, onState: state => states.push(state), onEvent: vi.fn() })
    await vi.advanceTimersByTimeAsync(60_000)
    expect(states).toEqual(['connecting', 'denied'])
    expect(request).toHaveBeenCalledTimes(1)
    expect(Socket.members).toHaveLength(0)
    close()
  })

  it('cesse le direct après l’expiration de session lors de la demande d’un nouveau ticket', async () => {
    vi.useFakeTimers()
    vi.stubGlobal('WebSocket', Socket)
    const request = vi.fn().mockResolvedValueOnce({ ticket: 'fixture' }).mockRejectedValueOnce(new ApiError(401, 'Expired'))
    const states: string[] = []
    const close = connectFleet({ base: '/api/v1', request: request as Transport, onState: state => states.push(state), onEvent: vi.fn() })
    await vi.advanceTimersByTimeAsync(0)
    Socket.members[0]!.emit({ type: 'snapshot', data: { stale_after_seconds: 60, items: [] } })
    Socket.members[0]!.onclose?.({ code: 4000 })
    await vi.advanceTimersByTimeAsync(60_000)
    expect(states.at(-1)).toBe('denied')
    expect(request).toHaveBeenCalledTimes(2)
    expect(Socket.members).toHaveLength(1)
    close()
  })

  it('keep the server classification and ages a recent position using time since receipt', () => {
    const position = { is_recent: true, age_seconds: 59 } as FleetPosition
    expect(isStale(timedPosition(position, 1_000), 60, 2_999)).toBe(false)
    expect(isStale(timedPosition(position, 1_000), 60, 3_000)).toBe(true)
    expect(isStale(timedPosition({ ...position, is_recent: false }, 1_000), 60, 1_000)).toBe(true)
  })
})
