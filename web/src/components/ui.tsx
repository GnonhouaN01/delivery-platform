import { CircleAlert, Inbox, Package, RotateCw } from 'lucide-react'
import { useEffect, useState, type ReactNode } from 'react'
import { Link } from 'react-router-dom'
import { errorMessage } from '../api/client'
import { labels, dateLabel } from '../api/delivery'
import type { Delivery, DeliveryStatus } from '../api/types'

export function Brand() {
  return <div className="brand"><span className="brand-mark"><Package size={22} strokeWidth={2.1} /></span><strong>Baby<span>Delivery</span></strong></div>
}

export function Badge({ status }: { status: DeliveryStatus }) {
  return <span className={'badge status-' + status.toLowerCase()}><i />{labels[status]}</span>
}

type Remote<T> = { pending: true } | { pending: false; data: T } | { pending: false; error: unknown }
export function useRemote<T>(load: (signal: AbortSignal) => Promise<T>) {
  const [state, setState] = useState<Remote<T>>({ pending: true })
  const [revision, setRevision] = useState(0)
  useEffect(() => {
    const controller = new AbortController()
    setState({ pending: true })
    load(controller.signal).then(
      data => { if (!controller.signal.aborted) setState({ pending: false, data }) },
      error => { if (!controller.signal.aborted) setState({ pending: false, error }) },
    )
    return () => controller.abort()
  }, [load, revision])
  return { state, retry: () => setRevision(count => count + 1) }
}

export function Loading() {
  return <div className="state" role="status"><span className="spinner" />Chargement…</div>
}

export function ErrorState({ error, retry }: { error: unknown; retry: () => void }) {
  return <div className="state" role="alert"><CircleAlert size={26} /><strong>{errorMessage(error)}</strong>
    <button type="button" className="button secondary" onClick={retry}><RotateCw size={15} /> Réessayer</button></div>
}

export function Empty({ children }: { children: ReactNode }) {
  return <div className="state"><Inbox size={28} /><strong>{children}</strong></div>
}

export function DeliveryTable({ items }: { items: Delivery[] }) {
  if (!items.length) return <Empty>Aucune livraison à afficher.</Empty>
  return <div className="table-wrap"><table>
    <thead><tr><th scope="col">Référence</th><th scope="col">Client</th><th scope="col">Chauffeur</th><th scope="col">Statut</th><th scope="col">Date souhaitée</th><th scope="col"><span className="sr-only">Détails</span></th></tr></thead>
    <tbody>{items.map(item => <tr key={item.id}>
      <td><Link className="reference" to={'/livraisons/' + item.id}>{item.reference}</Link></td>
      <td className="customer">{item.customer.nom}</td>
      <td>{item.assignment?.driver.user.nom ?? 'Non affecté'}</td>
      <td><Badge status={item.status} /></td><td>{dateLabel(item.date_souhaitee)}</td>
      <td><Link className="row-link" to={'/livraisons/' + item.id} aria-label={'Consulter ' + item.reference}>›</Link></td>
    </tr>)}</tbody>
  </table></div>
}
