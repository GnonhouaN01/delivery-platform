import { randomUUID } from 'expo-crypto'
import { File, Paths } from 'expo-file-system'
import type { ProofFile } from '../domain/types'

export function removeLocalProof(uri: string) {
  try {
    const file = new File(uri)
    if (file.uri.startsWith(Paths.cache.uri.replace(/\/$/, '') + '/') && file.exists) file.delete()
  } catch { /* Le cache Android reste la seule copie locale temporaire. */ }
}

export function saveSignature(data: string): ProofFile {
  const file = new File(Paths.cache, 'delivery-signature-' + randomUUID() + '.png')
  const pixels = data.replace(/^data:image\/png;base64,/, '')
  if (!pixels) throw new Error('Signature vide')
  try {
    file.create()
    file.write(pixels, { encoding: 'base64' })
    return { type: 'SIGNATURE', mime: 'image/png', uri: file.uri }
  } catch (error) {
    removeLocalProof(file.uri)
    throw error
  }
}
