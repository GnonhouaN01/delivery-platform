import { ApiError } from './client'
import type { FleetPosition, FleetSnapshot } from './supervision'
import type { Transport } from './types'

export type ConnectionState = 'connecting' | 'live' | 'offline' | 'denied'

export type FleetEvent =
  | { type: 'snapshot'; data: FleetSnapshot }
  | { type: 'location'; data: FleetPosition }
  | { type: 'mission'; data: { delivery_id: number; driver_id: number; status: string } }
  | { type: 'notification' }

export interface TimedPosition { position: FleetPosition; measuredAt: number }

function validPosition(data: FleetPosition | undefined): data is FleetPosition {
  return !!data && Number.isSafeInteger(data.driver_id) && Number.isSafeInteger(data.delivery_id)
    && typeof data.driver_nom === 'string' && typeof data.delivery_reference === 'string'
    && Number.isFinite(data.latitude) && Math.abs(data.latitude) <= 90
    && Number.isFinite(data.longitude) && Math.abs(data.longitude) <= 180
    && Number.isFinite(Date.parse(data.recorded_at)) && Number.isFinite(data.age_seconds)
    && data.age_seconds >= 0 && typeof data.is_recent === 'boolean'
}

export function timedPosition(position: FleetPosition, now = Date.now()): TimedPosition {
  return { position, measuredAt: now - position.age_seconds * 1_000 }
}

export function isStale(entry: TimedPosition, staleAfter: number, now: number) {
  return !entry.position.is_recent || now - entry.measuredAt >= (staleAfter + 1) * 1_000
}

export function fleetSocketUrl(base: string, pageUrl: string): URL {
  const origin = new URL(pageUrl).origin
  const url = new URL(base, origin + '/')
  if (!['http:', 'https:'].includes(url.protocol) || url.username || url.password || url.search || url.hash) {
    throw new Error('Base API invalide pour le suivi en direct')
  }
  url.protocol = url.protocol === 'https:' ? 'wss:' : 'ws:'
  url.pathname = url.pathname.replace(/\/+$/, '') + '/ws/fleet'
  return url
}

function decode(raw: string): FleetEvent | undefined {
  try {
    const message = JSON.parse(raw)
    const { type, data } = message
    if (type === 'notification' && Number.isSafeInteger(data?.id)) return { type }
    if (type === 'location' && validPosition(data)) return { type, data }
    if (type === 'snapshot' && Number.isFinite(data?.stale_after_seconds)
      && data.stale_after_seconds >= 0 && Array.isArray(data?.items) && data.items.every(validPosition)) return { type, data }
    if (type === 'mission' && Number.isSafeInteger(data?.delivery_id) && Number.isSafeInteger(data?.driver_id)
      && typeof data.status === 'string') return { type, data }
  } catch {
    // Un message invalide ne modifie pas les positions affichées.
  }
}

export function connectFleet({ base, request, onState, onEvent }: {
  base: string; request: Transport
  onState: (state: ConnectionState) => void; onEvent: (event: FleetEvent) => void
}) {
  let endpoint: URL
  try {
    endpoint = fleetSocketUrl(base, window.location.href)
  } catch {
    onState('offline')
    return () => {}
  }
  const controller = new AbortController()
  let socket: WebSocket | undefined
  let retry: ReturnType<typeof setTimeout> | undefined
  let handshake: ReturnType<typeof setTimeout> | undefined
  let heartbeat: ReturnType<typeof setInterval> | undefined
  let attempts = 0

  function clearConnectionTimers() {
    clearTimeout(handshake)
    clearInterval(heartbeat)
  }

  function reconnect() {
    if (controller.signal.aborted) return
    onState('offline')
    retry = setTimeout(open, Math.min(30_000, 1_000 * 2 ** Math.min(attempts++, 5)))
  }

  async function open() {
    onState(attempts ? 'offline' : 'connecting')
    try {
      const signal = AbortSignal.any([controller.signal, AbortSignal.timeout(12_000)])
      const { ticket } = await request<{ ticket: string }>('/ws/ticket', { method: 'POST', signal })
      if (controller.signal.aborted) return
      if (!ticket) throw new Error('Ticket absent')
      const url = new URL(endpoint)
      url.searchParams.set('ticket', ticket)
      const current = new WebSocket(url)
      socket = current
      handshake = setTimeout(() => current.close(), 12_000)
      let lastPong = Date.now()

      current.onmessage = ({ data }) => {
        if (controller.signal.aborted || current !== socket || typeof data !== 'string') return
        if (data === 'pong') {
          lastPong = Date.now()
          return
        }
        const event = decode(data)
        if (!event) return
        if (event.type === 'snapshot') {
          clearConnectionTimers()
          attempts = 0
          lastPong = Date.now()
          onState('live')
          heartbeat = setInterval(() => {
            if (Date.now() - lastPong > 45_000) current.close()
            else if (current.readyState === WebSocket.OPEN) current.send('ping')
          }, 20_000)
        }
        onEvent(event)
      }
      current.onclose = ({ code }) => {
        if (current !== socket || controller.signal.aborted) return
        clearConnectionTimers()
        socket = undefined
        if (code === 1008) onState('denied')
        else reconnect()
      }
    } catch (error) {
      if (controller.signal.aborted) return
      if (error instanceof ApiError && (error.status === 401 || error.status === 403)) onState('denied')
      else reconnect()
    }
  }

  void open()
  return () => {
    controller.abort()
    clearTimeout(retry)
    clearConnectionTimers()
    socket?.close()
  }
}
