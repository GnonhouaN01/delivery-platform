import type { LocationPoint, LocationResult, Mission, Page, Profile, Proof, ProofFile, Tokens } from '../domain/types'

export class ApiError extends Error {
  constructor(readonly status: number) { super('HTTP ' + status) }
}

export function errorMessage(error: unknown) {
  if (error instanceof ApiError) {
    switch (error.status) {
      case 401: return 'Identifiants invalides ou session expirée.'
      case 403: return 'Cette opération est réservée au chauffeur autorisé.'
      case 404: return 'Cette mission ou cette preuve est indisponible.'
      case 409: return 'Le statut de la mission ou le nombre de preuves ne permet plus cette opération. Actualisez la mission.'
      case 413: return 'L’image ou ses dimensions dépassent la limite autorisée.'
      case 415: return 'Le serveur a refusé le format de l’image.'
      case 422: return 'Vérifiez les informations saisies.'
      case 429: return 'Trop de tentatives. Réessayez dans un instant.'
    }
  }
  return 'Connexion au service impossible. Vérifiez le réseau et réessayez.'
}

interface Vault {
  read(): Promise<string | null>
  write(token: string): Promise<void>
  clear(): Promise<void>
}

interface Session { tokens: Tokens; rotation?: Promise<Tokens> }

type ProofUploadResult = { status: 'confirmed'; proof: Proof } | { status: 'uncertain'; proofs: Proof[] | null }

const json = (body: object): RequestInit => ({
  method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body),
})

export function proofBody(file: ProofFile) {
  const body = new FormData()
  body.append('type', file.type)
  // React Native transmet le fichier natif depuis son URI. Le réseau génère la frontière multipart.
  body.append('file', { uri: file.uri, type: file.mime, name: file.type.toLowerCase() + (file.mime === 'image/png' ? '.png' : '.jpg') } as unknown as Blob)
  return body
}

export class DriverApi {
  private session: Session | null = null

  constructor(
    private readonly base: string,
    private readonly vault: Vault,
    private readonly onSessionLost: () => void,
    private readonly transport: typeof fetch = fetch,
    private readonly multipart: (file: ProofFile) => FormData = proofBody,
  ) {}

  private async raw<T>(path: string, options: RequestInit = {}, accessToken?: string): Promise<T> {
    const controller = new AbortController()
    const signal = options.signal
    const abort = () => controller.abort()
    if (signal?.aborted) abort()
    signal?.addEventListener('abort', abort, { once: true })
    const timeout = setTimeout(abort, 20_000)
    const headers = new Headers(options.headers)
    headers.set('Accept', 'application/json')
    // React Native's fetch polyfill appends an undocumented query parameter
    // for RequestInit.cache. FastAPI's list schemas reject unknown parameters.
    headers.set('Cache-Control', 'no-store')
    if (accessToken) headers.set('Authorization', 'Bearer ' + accessToken)
    try {
      const response = await this.transport(this.base + path, { ...options, headers, signal: controller.signal })
      if (!response.ok) throw new ApiError(response.status)
      return response.status === 204 ? undefined as T : await response.json() as T
    } finally {
      clearTimeout(timeout)
      signal?.removeEventListener('abort', abort)
    }
  }

  private async lose(session: Session) {
    if (this.session !== session) return
    this.session = null
    try { await this.vault.clear() } finally { this.onSessionLost() }
  }

  private renew(session: Session, rejected?: Tokens): Promise<Tokens> {
    if (session.rotation) return session.rotation
    if (rejected && session.tokens !== rejected) return Promise.resolve(session.tokens)
    const previous = session.tokens.refresh_token
    session.rotation = (async () => {
      // Consommer la copie persistante avant tout envoi. Un crash ou un résultat
      // réseau incertain impose une nouvelle connexion au prochain lancement.
      await this.vault.clear()
      const tokens = await this.raw<Tokens>('/auth/refresh', json({ refresh_token: previous }))
      session.tokens = tokens
      if (this.session === session) await this.vault.write(tokens.refresh_token)
      return tokens
    })().catch(async () => {
      await this.lose(session).catch(() => undefined)
      throw new ApiError(401)
    }).finally(() => { session.rotation = undefined })
    return session.rotation
  }

  async request<T>(path: string, options?: RequestInit): Promise<T> {
    const session = this.session
    if (!session) throw new ApiError(401)
    const attempted = session.tokens
    const send = async (token: string) => {
      const result = await this.raw<T>(path, options, token)
      if (this.session !== session) throw new ApiError(401)
      return result
    }
    try {
      return await send(attempted.access_token)
    } catch (error) {
      if (!(error instanceof ApiError && error.status === 401) || options?.signal?.aborted || this.session !== session) throw error
      const token = await this.renew(session, attempted)
      if (this.session !== session || options?.signal?.aborted) throw new ApiError(401)
      try {
        return await send(token.access_token)
      } catch (retryError) {
        if (retryError instanceof ApiError && retryError.status === 401 && session.tokens === token) {
          await this.lose(session).catch(() => undefined)
        }
        throw retryError
      }
    }
  }

  private async driverProfile() {
    const profile = await this.request<Profile>('/auth/me')
    if (!profile.is_active || profile.role.code !== 'DRIVER') throw new ApiError(403)
    return profile
  }

  async login(email: string, password: string) {
    const tokens = await this.raw<Tokens>('/auth/login', {
      method: 'POST', headers: { 'Content-Type': 'application/x-www-form-urlencoded' },
      body: 'username=' + encodeURIComponent(email.trim()) + '&password=' + encodeURIComponent(password),
    })
    const session = { tokens }
    this.session = session
    try {
      const profile = await this.driverProfile()
      await this.vault.write(session.tokens.refresh_token)
      return profile
    } catch (error) {
      await this.logout().catch(() => undefined)
      throw error
    }
  }

  async restore() {
    const refresh = await this.vault.read()
    if (!refresh) return null
    const session = { tokens: { access_token: '', refresh_token: refresh, token_type: 'bearer' } }
    this.session = session
    try {
      await this.renew(session)
      return await this.driverProfile()
    } catch (error) {
      await this.logout().catch(() => undefined)
      throw error
    }
  }

  async logout() {
    const session = this.session
    this.session = null
    // Le successeur éventuel est celui à révoquer. Ne jamais réutiliser le jeton en cours de rotation.
    const tokens = session?.rotation ? await session.rotation.catch(() => null) : session?.tokens
    try {
      await this.vault.clear()
    } finally {
      if (tokens) await this.raw<void>('/auth/logout', json({ refresh_token: tokens.refresh_token }))
    }
  }

  missions(offset = 0, signal?: AbortSignal) {
    return this.request<Page<Mission>>('/missions?limit=20&offset=' + offset, { signal })
  }

  mission(id: number, signal?: AbortSignal) {
    return this.request<Mission>('/missions/' + id, { signal })
  }

  proofs(id: number, signal?: AbortSignal) {
    return this.request<Proof[]>('/missions/' + id + '/proofs', { signal })
  }

  transition(id: number, action: 'start' | 'complete' | 'fail', motif?: string) {
    return this.request<Mission>('/missions/' + id + '/' + action, motif === undefined ? { method: 'POST' } : json({ motif }))
  }

  saveRecipient(id: number, recipient_name: string) {
    return this.request<Proof>('/missions/' + id + '/proofs', json({ type: 'RECIPIENT_NAME', recipient_name }))
  }

  async upload(id: number, file: ProofFile): Promise<ProofUploadResult> {
    const session = this.session
    const body = this.multipart(file)
    try {
      const proof = await this.request<Proof>('/missions/' + id + '/proofs/upload', { method: 'POST', body })
      return { status: 'confirmed', proof }
    } catch (error) {
      if (this.session !== session) throw new ApiError(401)
      if (error instanceof ApiError && error.status < 500 && error.status !== 408) throw error
      // L’écriture peut avoir abouti avant la perte de la réponse. Seule la lecture est rejouée.
      const proofs = await this.proofs(id).catch(() => null)
      return { status: 'uncertain', proofs }
    }
  }

  sendLocations(points: LocationPoint[], signal?: AbortSignal) {
    return this.request<LocationResult>('/locations', { ...json({ points }), signal })
  }
}
