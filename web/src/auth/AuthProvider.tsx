import { createContext, useContext, useMemo, useState, type ReactNode } from 'react'
import { ApiClient } from '../api/client'
import type { Transport, User } from '../api/types'
import { demoRequest, demoUser } from '../api/demo'

interface Auth {
  user: User | null
  demo: boolean
  request: Transport
  error: string
  login: (email: string, password: string) => Promise<void>
  logout: () => Promise<void>
  startDemo: () => void
}

const AuthContext = createContext<Auth | null>(null)

export function AuthProvider({ children, apiBase, fetcher }: { children: ReactNode; apiBase?: string; fetcher?: typeof fetch }) {
  const [user, setUser] = useState<User | null>(null)
  const [demo, setDemo] = useState(false)
  const [error, setError] = useState('')
  const client = useMemo(() => new ApiClient(apiBase ?? import.meta.env.VITE_API_BASE_URL ?? '/api/v1', () => {
    setUser(null)
    setError('Votre session a expiré. Connectez-vous à nouveau.')
  }, fetcher), [apiBase, fetcher])

  async function login(email: string, password: string) {
    await client.login(email, password)
    try {
      setUser(await client.request<User>('/auth/me'))
      setDemo(false)
      setError('')
    } catch (cause) {
      await client.logout().catch(() => undefined)
      throw cause
    }
  }

  async function logout() {
    setUser(null)
    setDemo(false)
    try {
      if (!demo) await client.logout()
      setError('')
    } catch {
      setError('Session fermée dans ce navigateur. Le serveur n’a pas confirmé la déconnexion.')
    }
  }

  function startDemo() {
    setUser(demoUser)
    setDemo(true)
    setError('')
  }

  return <AuthContext.Provider value={{ user, demo, request: demo ? demoRequest : client.request, login, logout, startDemo, error }}>
    {children}
  </AuthContext.Provider>
}

export function useAuth() {
  const auth = useContext(AuthContext)
  if (!auth) throw new Error('AuthProvider is required')
  return auth
}
