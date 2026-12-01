import { randomUUID } from 'expo-crypto'
import * as Location from 'expo-location'
import { useEffect, useRef, useState } from 'react'
import { AppState } from 'react-native'
import { ApiError, errorMessage, type DriverApi } from '../api/client'
import { startLocationSender } from './sender'

export function useMissionLocation(api: DriverApi, missionId: number, eligible: boolean, refreshMission: () => void) {
  const [enabled, setEnabled] = useState(false)
  const [requesting, setRequesting] = useState(false)
  const [status, setStatus] = useState('')
  const [error, setError] = useState('')
  const [sentAt, setSentAt] = useState<string | null>(null)
  const cleanup = useRef<() => void>(() => {})
  const lastRefresh = useRef(refreshMission)
  lastRefresh.current = refreshMission

  async function enable() {
    setRequesting(true)
    setError('')
    try {
      const result = await Location.requestForegroundPermissionsAsync()
      if (!result.granted) {
        setError(result.canAskAgain ? 'Autorisez la localisation pendant l’utilisation de l’application.'
          : 'Activez la localisation pour Baby Delivery dans les paramètres Android.')
        return
      }
      setEnabled(true)
    } catch {
      setError('Impossible de demander l’autorisation de localisation.')
    } finally {
      setRequesting(false)
    }
  }

  function stop() {
    cleanup.current()
    setEnabled(false)
    setStatus('')
    setSentAt(null)
    setError('')
  }

  useEffect(() => {
    if (!eligible || !enabled) return
    let disposed = false
    let current: ReturnType<typeof startLocationSender> | undefined
    let subscription: Location.LocationSubscription | undefined
    let verification: AbortController | undefined

    function pause() {
      verification?.abort()
      verification = undefined
      current?.stop()
      current = undefined
      subscription?.remove()
      subscription = undefined
    }

    async function watch() {
      if (disposed || current || verification || AppState.currentState !== 'active') return
      const check = new AbortController()
      verification = check
      setStatus('Vérification de la mission…')
      try {
        const mission = await api.mission(missionId, check.signal)
        if (check.signal.aborted || disposed || AppState.currentState !== 'active') return
        if (mission.status !== 'EN_COURS') {
          setEnabled(false)
          setStatus('')
          lastRefresh.current()
          return
        }
      } catch (cause) {
        if (!check.signal.aborted) {
          setError(errorMessage(cause))
          setEnabled(false)
          setStatus('')
        }
        return
      } finally {
        if (verification === check) verification = undefined
      }
      setStatus('En attente d’une position…')
      const sender = startLocationSender({
        send: (points, signal) => api.sendLocations(points, signal),
        onResult(result) {
          if (result.rejected.some(point => point.reason === 'OUTSIDE_MISSION')) {
            pause()
            setEnabled(false)
            setError('Suivi arrêté par le serveur. Actualisation de la mission.')
            lastRefresh.current()
          } else if (result.accepted || result.duplicates) {
            setSentAt(new Date().toISOString())
            setError('')
            setStatus('Position transmise')
          } else if (result.rejected.length) {
            setError('Position rejetée. Vérifiez le signal GPS et l’heure de l’appareil.')
          }
        },
        onError(cause) {
          setError(errorMessage(cause))
          if (cause instanceof ApiError && (cause.status === 401 || cause.status === 403)) {
            pause()
            setEnabled(false)
          }
        },
      })
      current = sender
      void Location.watchPositionAsync({
        accuracy: Location.Accuracy.High,
        mayShowUserSettingsDialog: false,
        timeInterval: 5_000,
        distanceInterval: 0,
      }, point => {
        if (current !== sender || AppState.currentState !== 'active') return
        const { latitude, longitude, accuracy } = point.coords
        if (!Number.isFinite(latitude) || !Number.isFinite(longitude) || !Number.isFinite(point.timestamp)) return
        sender.offer({
          latitude, longitude, accuracy_m: accuracy === null || accuracy < 0 ? null : accuracy,
          client_event_id: randomUUID(), recorded_at: new Date(point.timestamp).toISOString(),
        })
      }, () => {
        if (current === sender) setError('Le signal GPS est indisponible.')
      }).then(value => {
        if (current === sender) subscription = value
        else value.remove()
      }).catch(() => {
        if (current !== sender) return
        pause()
        setEnabled(false)
        setError('Impossible de démarrer le suivi. Vérifiez la localisation Android.')
      })
    }

    cleanup.current = pause
    const listener = AppState.addEventListener('change', state => {
      if (state === 'active') void watch()
      else {
        pause()
        setStatus('Suivi suspendu hors premier plan')
      }
    })
    void watch()
    return () => {
      disposed = true
      listener.remove()
      pause()
      cleanup.current = () => {}
    }
  }, [api, eligible, enabled, missionId])

  return { enabled, requesting, status, sentAt, error, enable, stop }
}
