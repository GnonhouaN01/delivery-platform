import type { LocationPoint, LocationResult } from '../domain/types'

export function startLocationSender({
  send, onResult, onError, now = Date.now,
}: {
  send: (points: LocationPoint[], signal: AbortSignal) => Promise<LocationResult>
  onResult: (result: LocationResult) => void
  onError: (error: unknown) => void
  now?: () => number
}) {
  const controller = new AbortController()
  let pending: LocationPoint | undefined
  let busy = false
  let nextAt = 0
  let interval = 15_000

  function offer(point: LocationPoint) {
    if (controller.signal.aborted || busy || now() < nextAt) return
    pending ??= point
    const attempted = pending
    nextAt = now() + interval
    busy = true
    void send([attempted], controller.signal).then(result => {
      if (controller.signal.aborted) return
      pending = undefined
      if (Number.isFinite(result.send_interval_seconds) && result.send_interval_seconds > 0) {
        interval = Math.max(5_000, result.send_interval_seconds * 1000)
      }
      nextAt = now() + interval
      onResult(result)
    }).catch(error => {
      if (!controller.signal.aborted) onError(error)
    }).finally(() => { busy = false })
  }

  return {
    offer,
    stop() {
      pending = undefined
      controller.abort()
    },
  }
}
