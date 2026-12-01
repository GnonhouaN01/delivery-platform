import type { Tokens } from './types'

export class ApiError extends Error {
  constructor(public readonly status: number, message: string) {
    super(message)
  }
}

export function errorMessage(error: unknown): string {
  if (error instanceof ApiError) {
    if (error.status === 401) return 'Identifiants incorrects ou session expirée.'
    if (error.status === 403) return 'Vous n’avez pas accès à cette opération.'
    if (error.status === 404) return 'Cette ressource est introuvable.'
    if (error.status === 409) return 'L’opération est refusée dans l’état actuel. Vérifiez le statut et la disponibilité des ressources.'
    if (error.status === 413) return 'Ce rapport dépasse la limite d’export. Réduisez la période ou ajoutez des filtres.'
    if (error.status === 422) return 'Vérifiez les informations saisies.'
    if (error.status === 429) return 'Trop de tentatives. Réessayez dans quelques instants.'
  }
  return 'Le service est indisponible. Réessayez dans quelques instants.'
}

interface Session {
  tokens: Tokens
  rotation?: Promise<Tokens>
}

const unauthorized = () => new ApiError(401, 'Session expirée')
const json = <T,>(response: Response): Promise<T> => response.status === 204 ? Promise.resolve(undefined as T) : response.json()

export class ApiClient {
  private session: Session | null = null

  constructor(
    private readonly base: string,
    private readonly onSessionLost: () => void,
    private readonly transport: typeof fetch = (...args) => fetch(...args),
  ) {}

  private async raw(path: string, init?: RequestInit, accessToken?: string): Promise<Response> {
    const headers = new Headers(init?.headers)
    if (!headers.has('Accept')) headers.set('Accept', 'application/json')
    if (accessToken) headers.set('Authorization', 'Bearer ' + accessToken)
    const response = await this.transport(this.base.replace(/\/$/, '') + path, {
      ...init, headers, cache: 'no-store', redirect: 'error',
    })
    if (!response.ok) throw new ApiError(response.status, response.statusText)
    return response
  }

  async login(email: string, password: string) {
    const tokens = await this.raw('/auth/login', {
      method: 'POST', body: new URLSearchParams({ username: email, password }),
    }).then(json<Tokens>)
    this.session = { tokens }
  }

  private loseSession(session: Session) {
    if (this.session === session) {
      this.session = null
      this.onSessionLost()
    }
  }

  private refresh(session: Session, rejected: string): Promise<Tokens> {
    if (session.rotation) return session.rotation
    if (session.tokens.access_token !== rejected) return Promise.resolve(session.tokens)

    session.rotation = this.raw('/auth/refresh', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ refresh_token: session.tokens.refresh_token }),
    }).then(json<Tokens>).then(tokens => {
      session.tokens = tokens
      return tokens
    }).catch(() => {
      this.loseSession(session)
      // Un résultat réseau incertain ne doit jamais provoquer une seconde rotation.
      throw unauthorized()
    }).finally(() => {
      session.rotation = undefined
    })
    return session.rotation
  }

  private async authenticated(path: string, init?: RequestInit): Promise<Response> {
    const session = this.session
    if (!session) throw unauthorized()
    const accessToken = session.tokens.access_token
    try {
      return await this.raw(path, init, accessToken)
    } catch (error) {
      if (!(error instanceof ApiError) || error.status !== 401 || init?.signal?.aborted) throw error
      if (this.session !== session) throw unauthorized()
      const tokens = await this.refresh(session, accessToken)
      if (this.session !== session || init?.signal?.aborted) throw unauthorized()
      try {
        return await this.raw(path, init, tokens.access_token)
      } catch (retryError) {
        if (retryError instanceof ApiError && retryError.status === 401) this.loseSession(session)
        throw retryError
      }
    }
  }

  request = <T>(path: string, init?: RequestInit) => this.authenticated(path, init).then(json<T>)

  download = (path: string, mime: string, signal?: AbortSignal) =>
    this.authenticated(path, { headers: { Accept: mime }, signal })

  async logout() {
    const session = this.session
    if (!session) return
    this.session = null
    const tokens = session.rotation ? await session.rotation : session.tokens
    await this.raw('/auth/logout', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ refresh_token: tokens.refresh_token }),
    })
  }
}
