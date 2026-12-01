import { ChevronLeft, ChevronRight } from 'lucide-react'
import { useRef, useState, type FormEvent, type ReactNode } from 'react'
import { errorMessage } from '../api/client'
import type { Page } from '../api/types'

export const value = (data: FormData, name: string) => String(data.get(name) ?? '').trim()

export class FormError extends Error {}

export function AsyncForm({ submit, children, label, success }: {
  submit: (data: FormData) => Promise<void>
  children: ReactNode
  label: string
  success?: string
}) {
  const [busy, setBusy] = useState(false)
  const [message, setMessage] = useState('')
  const [done, setDone] = useState(false)
  const running = useRef(false)

  async function send(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    if (running.current) return
    const form = event.currentTarget
    running.current = true
    setBusy(true)
    setDone(false)
    setMessage('')
    try {
      await submit(new FormData(form))
      if (success) form.reset()
      setDone(true)
    } catch (error) {
      setMessage(error instanceof FormError ? error.message : errorMessage(error))
    } finally {
      running.current = false
      setBusy(false)
    }
  }

  return <form className="workflow-form" onSubmit={send} aria-busy={busy}>
    {message && <p className="form-error" role="alert">{message}</p>}
    {done && success && <p className="form-success" role="status">{success}</p>}
    <fieldset disabled={busy}>{children}</fieldset>
    <div className="form-buttons"><button type="submit" className="button primary" disabled={busy}>{busy ? 'Enregistrement…' : label}</button></div>
  </form>
}

export function PanelHeading({ title, children }: { title: string; children?: ReactNode }) {
  return <div className="section-heading panel-heading"><h2>{title}</h2>{children}</div>
}

export function Pagination<T>({ page, onOffset }: { page: Page<T>; onOffset: (offset: number) => void }) {
  return <div className="pagination"><span>{page.items.length ? (page.offset + 1) + '–' + (page.offset + page.items.length) + ' sur ' + page.total : '0 résultat'}</span>
    <div><button type="button" className="button secondary" aria-label="Page précédente" disabled={!page.offset}
      onClick={() => onOffset(Math.max(0, page.offset - page.limit))}><ChevronLeft size={17} /></button>
      <button type="button" className="button secondary" aria-label="Page suivante" disabled={page.offset + page.limit >= page.total}
        onClick={() => onOffset(page.offset + page.limit)}><ChevronRight size={17} /></button></div>
  </div>
}
