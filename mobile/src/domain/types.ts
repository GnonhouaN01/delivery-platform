export type DeliveryStatus = 'EN_ATTENTE' | 'AFFECTEE' | 'EN_COURS' | 'LIVREE' | 'ECHEC' | 'ANNULEE'

export interface Profile {
  id: number
  nom: string
  email: string
  is_active: boolean
  role: { code: string; libelle: string }
}

export interface Tokens {
  access_token: string
  refresh_token: string
  token_type: string
}

export interface Mission {
  id: number
  reference: string
  status: DeliveryStatus
  date_souhaitee: string
  consignes: string | null
  customer: { nom: string; telephone: string }
  pickup_address: { libelle: string; adresse: string; latitude: number | null; longitude: number | null }
  destination_address: Mission['pickup_address']
  vehicle: { immatriculation: string; marque: string; modele: string; type: string }
  assigned_at: string
  started_at: string | null
  ended_at: string | null
}

export interface Page<T> { items: T[]; total: number; limit: number; offset: number }
export type FileProof = 'PHOTO' | 'SIGNATURE'

export interface Proof {
  id: number
  delivery_id: number
  type: FileProof | 'RECIPIENT_NAME'
  recipient_name: string | null
  content_type: string | null
  size_bytes: number | null
  has_file: boolean
  created_by_id: number
  created_at: string
}

export interface ProofFile {
  type: FileProof
  uri: string
  mime: 'image/jpeg' | 'image/png'
}

export interface LocationPoint {
  client_event_id: string
  latitude: number
  longitude: number
  accuracy_m: number | null
  recorded_at: string
}

export interface LocationResult {
  accepted: number
  duplicates: number
  rejected: Array<{ client_event_id: string; reason: 'INVALID_COORDINATES' | 'INVALID_ACCURACY' | 'IN_THE_FUTURE' | 'TOO_OLD' | 'OUTSIDE_MISSION' }>
  send_interval_seconds: number
}
