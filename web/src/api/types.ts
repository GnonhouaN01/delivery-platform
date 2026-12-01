export const statuses = ['EN_ATTENTE', 'AFFECTEE', 'EN_COURS', 'LIVREE', 'ECHEC', 'ANNULEE'] as const
export type DeliveryStatus = typeof statuses[number]
export interface Tokens { access_token: string; refresh_token: string; token_type: string }
export interface User { id: number; nom: string; email: string; is_active: boolean; role: { code: string; libelle: string }; created_at: string }
export interface Page<T> { items: T[]; total: number; limit: number; offset: number }
export interface Customer { id: number; nom: string; telephone: string; email: string | null; is_active: boolean }
export interface Address { id: number; libelle: string; adresse: string; customer_id?: number | null; is_active?: boolean }
export interface Driver { id: number; user: { nom: string }; telephone: string; is_assignable: boolean }
export interface Vehicle { id: number; immatriculation: string; marque: string; modele: string; capacity_kg: number; is_assignable: boolean }
export interface History { id: number; old_status: DeliveryStatus | null; new_status: DeliveryStatus; motif: string | null; changed_by_id: number; changed_at: string }
export interface Proof {
  id: number; delivery_id: number; type: 'RECIPIENT_NAME' | 'PHOTO' | 'SIGNATURE'; recipient_name: string | null
  content_type: string | null; size_bytes: number | null; has_file: boolean; created_by_id: number; created_at: string
}
export interface Mission {
  id: number; reference: string; status: DeliveryStatus; date_souhaitee: string; consignes: string | null
  customer: { nom: string; telephone: string }; pickup_address: Address; destination_address: Address
  vehicle: { immatriculation: string }; assigned_at: string; started_at: string | null; ended_at: string | null
}
export interface Delivery {
  id: number; reference: string; status: DeliveryStatus; date_souhaitee: string
  created_at: string; consignes: string | null
  customer: { id: number; nom: string; telephone: string }
  pickup_address: Address; destination_address: Address
  assignment: {
    driver: { id?: number; user: { nom: string } }; vehicle: { id?: number; immatriculation: string }
    assigned_at?: string; started_at?: string | null; ended_at?: string | null
  } | null
}
export interface DashboardSummary {
  generated_at: string
  period: { date_from: string | null; date_to: string | null }
  deliveries: { total: number; by_status: Record<DeliveryStatus, number>; late: number }
  success_rate_percent: number | null
}
export type Transport = <T>(path: string, init?: RequestInit) => Promise<T>
