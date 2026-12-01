import { createContext, useCallback, useContext, useEffect, useState, type ReactNode } from 'react'
import { useAuth } from './AuthProvider'
import { connectFleet, timedPosition, type ConnectionState, type TimedPosition } from '../api/realtime'

const initial = { connection: 'connecting' as ConnectionState, unreadRevision: 0, missionRevision: 0,
  fleet: new Map<number, TimedPosition>(), staleAfter: null as number | null }

const RealtimeContext = createContext({ ...initial, refreshNotifications: () => {} })

export function RealtimeProvider({ children }: { children: ReactNode }) {
  const { user, request, demo, base } = useAuth()
  const [state, setState] = useState(initial)
  const refreshNotifications = useCallback(() => {
    setState(previous => ({ ...previous, unreadRevision: previous.unreadRevision + 1 }))
  }, [])
  useEffect(() => {
    if (demo || !user || !['ADMIN', 'MANAGER'].includes(user.role.code) || typeof WebSocket === 'undefined') return
    return connectFleet({
      base, request,
      onState: connection => setState(previous => ({ ...previous, connection })),
      onEvent: event => {
        if (event.type === 'snapshot') {
          const now = Date.now()
          const fleet = new Map(event.data.items.map(row => [row.driver_id, timedPosition(row, now)]))
          setState(previous => ({ ...previous, fleet, staleAfter: event.data.stale_after_seconds,
            missionRevision: previous.missionRevision + 1, unreadRevision: previous.unreadRevision + 1 }))
        } else if (event.type === 'notification') {
          refreshNotifications()
        } else if (event.type === 'mission') {
          setState(previous => {
            const fleet = new Map(previous.fleet)
            if (event.data.status !== 'EN_COURS' && fleet.get(event.data.driver_id)?.position.delivery_id === event.data.delivery_id) {
              fleet.delete(event.data.driver_id)
            }
            return { ...previous, fleet, missionRevision: previous.missionRevision + 1 }
          })
        } else {
          const incoming = timedPosition(event.data)
          setState(previous => {
            const old = previous.fleet.get(event.data.driver_id)
            if (old && Date.parse(old.position.recorded_at) >= Date.parse(event.data.recorded_at)) return previous
            const fleet = new Map(previous.fleet).set(event.data.driver_id, incoming)
            return { ...previous, fleet }
          })
        }
      },
    })
  }, [base, demo, request, user, refreshNotifications])
  return <RealtimeContext.Provider value={{ ...state, refreshNotifications }}>{children}</RealtimeContext.Provider>
}

export const useRealtime = () => useContext(RealtimeContext)
