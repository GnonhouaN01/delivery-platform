interface Tiles {
  url: string
  attribution: string
  attributionUrl?: string
}

export function tileConfiguration(template = '', credit = '', link = '', origin = window.location.origin):
  { state: 'missing' | 'invalid' } | { state: 'configured'; tiles: Tiles } {
  const url = template.trim()
  const attribution = credit.trim()
  const attributionUrl = link.trim()
  if (!url) return { state: 'missing' }
  if (!attribution || !['{x}', '{y}', '{z}'].every(token => url.includes(token))) return { state: 'invalid' }

  try {
    const parsed = new URL(url.replace(/\{[a-z]+\}/gi, '0'), origin)
    const relative = url.startsWith('/') && !url.startsWith('//') && parsed.origin === origin
    if ((!relative && !url.startsWith('https://')) || parsed.username || parsed.password || parsed.hash) return { state: 'invalid' }
    if (attributionUrl) {
      const target = new URL(attributionUrl)
      if (target.protocol !== 'https:' || target.username || target.password) return { state: 'invalid' }
    }
    return { state: 'configured', tiles: { url, attribution, attributionUrl } }
  } catch {
    return { state: 'invalid' }
  }
}

export function tileAttribution({ attribution, attributionUrl }: Tiles) {
  const content = document.createElement('span')
  if (attributionUrl) {
    const link = document.createElement('a')
    link.href = attributionUrl
    link.rel = 'noreferrer'
    link.textContent = attribution
    content.append(link)
  } else {
    content.textContent = attribution
  }
  return content.innerHTML
}
