export function apiBase(value: string | undefined, development: boolean) {
  const input = value?.trim() || (development ? 'http://10.0.2.2:8000/api/v1' : '')
  let url: URL
  try { url = new URL(input) } catch { throw new Error('Configurez l’URL de FastAPI dans EXPO_PUBLIC_API_URL.') }
  if (url.username || url.password || url.search || url.hash || url.pathname.replace(/\/$/, '') !== '/api/v1'
    || (url.protocol !== 'https:' && !(development && url.protocol === 'http:' && url.hostname === '10.0.2.2'))) {
    throw new Error('Utilisez une URL HTTPS terminée par /api/v1, ou l’adresse HTTP de l’émulateur en développement.')
  }
  return url.origin + '/api/v1'
}
