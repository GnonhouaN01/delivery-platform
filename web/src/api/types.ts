export const statuses = ['EN_ATTENTE', 'AFFECTEE', 'EN_COURS', 'LIVREE', 'ECHEC', 'ANNULEE'] as const
export type DeliveryStatus = typeof statuses[number]
export interface Tokens { access_token: string; refresh_token: string; token_type: string }
export interface User { id: number; nom: string; email: string; is_active: boolean; role: { code: string; libelle: string }; created_at: string }
export interface Page<T> { items: T[]; total: number; limit: number; offset: number }
export interface Address { id: number; libelle: string; adresse: string }
export interface Delivery {
  id: number; reference: string; status: DeliveryStatus; date_souhaitee: string
  created_at: string; consignes: string | null
  customer: { id: number; nom: string; telephone: string }
  pickup_address: Address; destination_address: Address
  assignment: { driver: { user: { nom: string } }; vehicle: { immatriculation: string } } | null
}
export interface DashboardSummary {
  generated_at: string
  period: { date_from: string | null; date_to: string | null }
  deliveries: { total: number; by_status: Record<DeliveryStatus, number>; late: number }
  success_rate_percent: number | null
}
export type Transport = <T>(path: string, init?: RequestInit) => Promise<T>
