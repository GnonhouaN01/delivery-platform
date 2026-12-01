import type { DeliveryStatus, FileProof, Proof } from './types'

export const statusLabel: Record<DeliveryStatus, string> = {
  EN_ATTENTE: 'En attente', AFFECTEE: 'À démarrer', EN_COURS: 'En cours',
  LIVREE: 'Livrée', ECHEC: 'Échec', ANNULEE: 'Annulée',
}

export function missionActions(status: DeliveryStatus) {
  return { start: status === 'AFFECTEE', active: status === 'EN_COURS' }
}

export function meetsProofRule(proofs: Proof[]) {
  return proofs.some(proof => proof.type === 'RECIPIENT_NAME' || proof.type === 'SIGNATURE')
}

export function validateLogin(email: string, password: string) {
  if (!/^[^\s@]+@[^\s@]+\.[^\s@]+$/.test(email.trim())) return 'Saisissez une adresse e-mail valide.'
  if (!password) return 'Saisissez votre mot de passe.'
}

export function acceptedImage(type: FileProof, mime: string) {
  return mime === 'image/png' || (type === 'PHOTO' && mime === 'image/jpeg')
}
