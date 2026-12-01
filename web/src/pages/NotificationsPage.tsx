import { useCallback, useRef, useState } from 'react'
import { Link } from 'react-router-dom'
import { errorMessage } from '../api/client'
import { notificationTypes, type NotificationPage } from '../api/supervision'
import { pagePath } from '../api/workflow'
import { useAuth } from '../auth/AuthProvider'
import { useRealtime } from '../auth/RealtimeProvider'
import { formatTime, useInterval } from '../components/supervision'
import { Empty, ErrorState, Loading, useRemote } from '../components/ui'
import { Pagination, PanelHeading } from '../components/workflow'

export function NotificationsPage() {
  const { request, demo, user } = useAuth()
  const { unreadRevision, refreshNotifications, connection } = useRealtime()
  const [unread, setUnread] = useState(false)
  const [type, setType] = useState('')
  const [offset, setOffset] = useState(0)
  const [busy, setBusy] = useState(false)
  const [notice, setNotice] = useState('')
  const [failure, setFailure] = useState('')
  const writing = useRef(false)
  const [poll, setPoll] = useState(0)
  const load = useCallback((signal: AbortSignal) => request<NotificationPage>(
    pagePath('/notifications', { ...(unread ? { unread_only: 'true' } : {}), ...(type ? { type } : {}) }, offset),
    { signal },
  ), [request, unread, type, offset, unreadRevision, poll])
  const { state, retry } = useRemote(load)
  // Réconciliation des lectures et des notifications arrivées pendant une coupure.
  useInterval(() => { if (!writing.current && !document.hidden) setPoll(p => p + 1) }, demo ? null : 30_000)

  async function mark(id?: number) {
    if (writing.current) return
    writing.current = true
    setBusy(true)
    setNotice('')
    setFailure('')
    try {
      if (id === undefined) await request('/notifications/read-all', { method: 'POST' })
      else await request('/notifications/' + id + '/read', { method: 'PATCH' })
      setNotice(id === undefined ? 'Toutes les notifications sont marquées comme lues.' : 'Notification marquée comme lue.')
      setOffset(0)
      refreshNotifications()
    } catch (cause) {
      setFailure(errorMessage(cause))
    } finally {
      writing.current = false
      setBusy(false)
    }
  }

  const page = state.pending || 'error' in state ? null : state.data
  const channel = demo ? 'Démonstration' : connection === 'live' ? 'Mises à jour en direct' : 'Actualisation toutes les 30 secondes'

  return <>
    <div className="page-heading"><div><h1>Notifications</h1><p>{channel}</p></div>
      <button type="button" className="button secondary" onClick={retry}>Actualiser</button></div>
    <section className="panel">
      <PanelHeading title={page ? page.unread_count + ' non lue(s)' : 'Boîte de réception'}>
        <button type="button" className="button secondary" disabled={busy || !page?.unread_count} onClick={() => void mark()}>Tout marquer comme lu</button>
      </PanelHeading>
      <div className="supervision-toolbar">
        <label><input type="checkbox" checked={unread} onChange={event => { setUnread(event.target.checked); setOffset(0) }} /> Non lues uniquement</label>
        <label>Type <select value={type} onChange={event => { setType(event.target.value); setOffset(0) }}>
          <option value="">Tous les types</option>
          {Object.entries(notificationTypes).map(([code, label]) => <option key={code} value={code}>{label}</option>)}
        </select></label>
      </div>
      {notice && <p className="form-success feedback" role="status">{notice}</p>}
      {failure && <p className="form-error feedback" role="alert">{failure}</p>}
      {state.pending ? <Loading /> : 'error' in state ? <ErrorState error={state.error} retry={retry} /> : <>
        {state.data.items.length ? <ul className="resource-list">{state.data.items.map(item => <li key={item.id} className={item.read_at ? '' : 'unread-row'}>
          <div><strong>{item.titre}</strong><small>{item.message}</small>
            <small><time dateTime={item.created_at}>{formatTime(item.created_at)}</time> · {notificationTypes[item.type] ?? item.type}</small>
            {item.delivery_id !== null && <Link className="back-link" to={(user?.role.code === 'DRIVER' ? '/missions/' : '/livraisons/') + item.delivery_id}>Consulter la livraison</Link>}
          </div>
          <span className={'badge ' + (item.read_at ? 'status-annulee' : 'status-en_cours')}>{item.read_at ? 'Lue' : 'Non lue'}</span>
          {!item.read_at && <button type="button" className="button secondary" disabled={busy} onClick={() => void mark(item.id)}>Marquer comme lue</button>}
        </li>)}</ul> : <Empty>Aucune notification à afficher.</Empty>}
        <Pagination page={state.data} onOffset={setOffset} />
      </>}
    </section>
  </>
}
