import { createContext, useContext, useMemo, useState, type ReactNode } from 'react'
import { ApiClient } from '../api/client'
import type { Transport, User } from '../api/types'
import { createDemoRequest, demoUser } from '../api/demo'

interface Auth {
  user: User | null
  demo: boolean
  request: Transport
  base: string
  download: ApiClient['download']
  error: string
  login: (email: string, password: string) => Promise<void>
  logout: () => Promise<void>
  startDemo: () => void
}

const AuthContext = createContext<Auth | null>(null)

export function AuthProvider({ children, apiBase, fetcher }: { children: ReactNode; apiBase?: string; fetcher?: typeof fetch }) {
  const [user, setUser] = useState<User | null>(null)
  const [simulation, setSimulation] = useState<Transport | null>(null)
  const demo = simulation !== null
  const [error, setError] = useState('')
  const base = apiBase ?? import.meta.env.VITE_API_BASE_URL ?? '/api/v1'
  const client = useMemo(() => new ApiClient(base, () => {
    setUser(null)
    setError('Votre session a expiré. Connectez-vous à nouveau.')
  }, fetcher), [base, fetcher])

  async function login(email: string, password: string) {
    await client.login(email, password)
    try {
      setUser(await client.request<User>('/auth/me'))
      setSimulation(null)
      setError('')
    } catch (cause) {
      await client.logout().catch(() => undefined)
      throw cause
    }
  }

  async function logout() {
    setUser(null)
    setSimulation(null)
    try {
      if (!demo) await client.logout()
      setError('')
    } catch {
      setError('Session fermée dans ce navigateur. Le serveur n’a pas confirmé la déconnexion.')
    }
  }

  function startDemo() {
    setUser(demoUser)
    setSimulation(() => createDemoRequest())
    setError('')
  }

  return <AuthContext.Provider value={{ user, demo, base, request: simulation ?? client.request, download: client.download, login, logout, startDemo, error }}>
    {children}
  </AuthContext.Provider>
}

export function useAuth() {
  const auth = useContext(AuthContext)
  if (!auth) throw new Error('AuthProvider is required')
  return auth
}
