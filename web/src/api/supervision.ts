import type { DeliveryStatus, Page } from './types'

export interface FleetPosition {
  driver_id: number
  driver_nom: string
  delivery_id: number
  delivery_reference: string
  latitude: number
  longitude: number
  accuracy_m: number | null
  recorded_at: string
  received_at: string
  age_seconds: number
  is_recent: boolean
}

export interface FleetSnapshot {
  generated_at: string
  stale_after_seconds: number
  items: FleetPosition[]
}

export const notificationTypes = {
  MISSION_ASSIGNED: 'Mission affectée',
  MISSION_UPDATED: 'Mission modifiée',
  MISSION_UNASSIGNED: 'Mission désaffectée',
  MISSION_CANCELLED: 'Mission annulée',
  MISSION_STARTED: 'Mission démarrée',
  MISSION_COMPLETED: 'Mission livrée',
  MISSION_FAILED: 'Échec de mission',
  DELIVERY_CANCELLED: 'Livraison annulée',
  DELIVERY_LATE: 'Livraison en retard',
} as const

export interface Notification {
  id: number
  type: keyof typeof notificationTypes
  titre: string
  message: string
  delivery_id: number | null
  read_at: string | null
  created_at: string
}

export interface NotificationPage extends Page<Notification> {
  unread_count: number
}

export interface ReportRow {
  delivery_id: number
  reference: string
  status: DeliveryStatus
  date_souhaitee: string
  driver_nom: string | null
  vehicle_plate: string | null
  started_at: string | null
  ended_at: string | null
  is_late: boolean
  delay_minutes: number | null
  motif: string | null
}

export const auditActions = {
  LOGIN_SUCCESS: 'Connexion réussie', LOGIN_FAILED: 'Connexion refusée', LOGIN_INACTIVE: 'Compte inactif',
  LOGOUT: 'Déconnexion', REFRESH_REUSE_DETECTED: 'Réutilisation de jeton détectée',
  PASSWORD_CHANGED: 'Mot de passe changé', PASSWORD_RESET: 'Mot de passe réinitialisé',
  USER_CREATED: 'Compte créé', USER_UPDATED: 'Compte modifié',
  DRIVER_CREATED: 'Chauffeur créé', DRIVER_UPDATED: 'Chauffeur modifié',
  VEHICLE_CREATED: 'Véhicule créé', VEHICLE_UPDATED: 'Véhicule modifié',
  CUSTOMER_CREATED: 'Client créé', CUSTOMER_UPDATED: 'Client modifié',
  ADDRESS_CREATED: 'Adresse créée', ADDRESS_UPDATED: 'Adresse modifiée',
  DELIVERY_ASSIGNED: 'Livraison affectée', DELIVERY_UNASSIGNED: 'Livraison désaffectée', DELIVERY_CANCELLED: 'Livraison annulée',
  REPORT_EXPORTED: 'Rapport exporté', DRIVER_LOCATIONS_VIEWED: 'Positions consultées',
  PROOF_FILE_VIEWED: 'Fichier de preuve consulté', AUDIT_PURGED: 'Journal purgé',
} as const

export interface AuditEntry {
  id: number
  created_at: string
  action: keyof typeof auditActions
  actor_id: number | null
  target_type: string | null
  target_id: number | null
  details: Record<string, unknown>
  request_id: string | null
}

export type ReportFormat = 'csv' | 'pdf'
