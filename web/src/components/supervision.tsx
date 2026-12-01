import { useEffect, useRef } from 'react'
import { FormError, value } from './workflow'

const dateTime = new Intl.DateTimeFormat('fr-FR', { dateStyle: 'short', timeStyle: 'medium' })
export const formatTime = (date: string) => dateTime.format(new Date(date))

export function timeRange(data: FormData) {
  const result: Record<string, string> = {}
  for (const field of ['date_from', 'date_to'] as const) {
    const input = value(data, field)
    if (!input) continue
    const date = new Date(input)
    if (!Number.isFinite(date.getTime())) throw new FormError('Saisissez une date valide.')
    result[field] = date.toISOString()
  }
  if (result.date_from && result.date_to && result.date_from > result.date_to) {
    throw new FormError('La date de fin doit être postérieure ou égale à la date de début.')
  }
  return result
}

export function DateRangeFields() {
  return <>
    <label>Du (heure locale)<input name="date_from" type="datetime-local" /></label>
    <label>Au (heure locale)<input name="date_to" type="datetime-local" /></label>
  </>
}

export function useInterval(callback: () => void, delay: number | null) {
  const latest = useRef(callback)
  useEffect(() => { latest.current = callback }, [callback])
  useEffect(() => {
    if (delay === null) return
    const timer = setInterval(() => latest.current(), delay)
    return () => clearInterval(timer)
  }, [delay])
}
