import { createContext, useContext, useEffect, useMemo, useRef, useState, type ReactNode } from 'react'
import { DriverApi } from '../api/client'
import { sessionVault } from '../api/vault'
import type { Profile } from '../domain/types'

interface SessionState {
  api: DriverApi
  profile: Profile | null
  pending: boolean
  notice: string
  login: (email: string, password: string) => Promise<void>
  logout: () => Promise<void>
}

const SessionContext = createContext<SessionState | null>(null)

export function SessionProvider({ base, children }: { base: string; children: ReactNode }) {
  const [profile, setProfile] = useState<Profile | null>(null)
  const [pending, setPending] = useState(true)
  const [notice, setNotice] = useState('')
  const action = useRef(false)
  const api = useMemo(() => new DriverApi(base, sessionVault(base), () => {
    setProfile(null)
    setNotice('Votre session a expiré. Reconnectez-vous.')
  }), [base])

  useEffect(() => {
    let mounted = true
    void api.restore().then(driver => {
      if (mounted) setProfile(driver)
    }).catch(() => {
      if (mounted) setNotice('La session précédente n’a pas pu être reprise. Reconnectez-vous.')
    }).finally(() => {
      if (mounted) setPending(false)
    })
    return () => { mounted = false }
  }, [api])

  async function login(email: string, password: string) {
    if (action.current) return
    action.current = true
    setNotice('')
    try { setProfile(await api.login(email, password)) } finally { action.current = false }
  }

  async function logout() {
    if (action.current) return
    action.current = true
    setPending(true)
    setProfile(null)
    try {
      await api.logout()
      setNotice('')
    } catch {
      setNotice('Session arrêtée dans l’application. La révocation n’a pas été confirmée par le serveur.')
    } finally {
      action.current = false
      setPending(false)
    }
  }

  return <SessionContext.Provider value={{ api, profile, pending, notice, login, logout }}>{children}</SessionContext.Provider>
}

export function useSession() {
  const session = useContext(SessionContext)
  if (!session) throw new Error('SessionProvider required')
  return session
}
