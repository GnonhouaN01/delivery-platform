import { useCallback, useEffect, useState } from 'react'
import { Bell, Building2, ChartNoAxesCombined, ChevronDown, ClipboardList, LayoutDashboard, LogOut, MapPin, Menu, Package, Route, Truck, UsersRound, X } from 'lucide-react'
import { Link, NavLink, Outlet, useLocation } from 'react-router-dom'
import { useAuth } from '../auth/AuthProvider'
import { useRealtime } from '../auth/RealtimeProvider'
import { useInterval } from '../components/supervision'
import { Brand } from '../components/ui'
import type { NotificationPage } from '../api/supervision'

export const nav = [
  { path: '/tableau-de-bord', label: 'Tableau de bord', icon: LayoutDashboard },
  { path: '/livraisons', label: 'Livraisons', icon: Package },
  { path: '/affectations', label: 'Affectations', icon: Route },
  { path: '/suivi', label: 'Suivi en direct', icon: MapPin },
  { path: '/chauffeurs', label: 'Chauffeurs', icon: UsersRound },
  { path: '/vehicules', label: 'Véhicules', icon: Truck },
  { path: '/clients', label: 'Clients', icon: Building2 },
  { path: '/rapports', label: 'Rapports', icon: ChartNoAxesCombined },
  { path: '/notifications', label: 'Notifications', icon: Bell },
  { path: '/audit', label: 'Journal d’audit', icon: ClipboardList, adminOnly: true },
]

export function AdminLayout() {
  const { user, demo, logout, request } = useAuth()
  const { unreadRevision } = useRealtime()
  const [unread, setUnread] = useState<number | null>(null)
  const [poll, setPoll] = useState(0)
  const loadCount = useCallback((signal: AbortSignal) => request<NotificationPage>('/notifications?limit=1', { signal }), [request])
  useEffect(() => {
    const controller = new AbortController()
    void loadCount(controller.signal).then(page => {
      if (!controller.signal.aborted && Number.isSafeInteger(page.unread_count)) setUnread(page.unread_count)
    }).catch(() => { if (!controller.signal.aborted) setUnread(null) })
    return () => controller.abort()
  }, [loadCount, unreadRevision, poll])
  useInterval(() => { if (!document.hidden) setPoll(value => value + 1) }, demo ? null : 30_000)
  const location = useLocation()
  const [menu, setMenu] = useState(false)
  useEffect(() => setMenu(false), [location.pathname])
  const driver = user?.role.code === 'DRIVER'
  const entries = driver ? [{ path: '/missions', label: 'Mes missions', icon: Route },
    { path: '/notifications', label: 'Notifications', icon: Bell }] :
    nav.filter(item => !item.adminOnly || user?.role.code === 'ADMIN')
  const current = entries.find(item => location.pathname.startsWith(item.path))
  const initials = user?.nom.trim().split(/\s+/).slice(0, 2).map(name => name[0]).join('').toUpperCase()

  return <div className="shell">
    <a href="#contenu" className="skip-link">Aller au contenu</a>
    {menu && <button type="button" aria-label="Fermer la navigation" className="scrim" onClick={() => setMenu(false)} />}
    <aside className={'sidebar ' + (menu ? 'sidebar-open' : '')} id="navigation">
      <Link className="sidebar-brand" to={driver ? '/missions' : '/tableau-de-bord'} aria-label="Baby Delivery, accueil"><Brand /></Link>
      <button type="button" className="icon-button sidebar-close" onClick={() => setMenu(false)} aria-label="Fermer le menu"><X size={20} /></button>
      <nav aria-label="Navigation principale">
        <span className="nav-group">Pilotage</span>
        {entries.slice(0, 4).map(({ path, label, icon: Icon }) => <NavLink key={path} to={path}><Icon size={19} />{label}</NavLink>)}
        {!driver && <span className="nav-group">Gestion</span>}
        {entries.slice(4).map(({ path, label, icon: Icon }) => <NavLink key={path} to={path}><Icon size={19} />{label}</NavLink>)}
      </nav>
      <div className="sidebar-footer"><span className="sidebar-dot" /> Espace de gestion</div>
    </aside>
    <div className="app-main">
      <header className="topbar">
        <div className="breadcrumb">
          <button type="button" className="icon-button mobile-menu" aria-label="Ouvrir la navigation" aria-expanded={menu} aria-controls="navigation" onClick={() => setMenu(!menu)}><Menu size={22} /></button>
          <span>Gestion</span><span aria-hidden="true">/</span><strong>{current?.label ?? 'Espace de gestion'}</strong>
        </div>
        <div className="top-actions">
          {demo && <span className="demo-label">Démonstration</span>}
          <Link className="icon-button notification-button" to="/notifications"
            aria-label={unread === null ? 'Notifications' : 'Notifications, ' + unread + ' non lues'}>
            <Bell size={20} />{!!unread && <span className="notification-count" aria-hidden="true">{unread > 99 ? '99+' : unread}</span>}
          </Link>
          <details className="profile">
            <summary><span className="avatar">{initials}</span><span className="profile-text"><strong>{user?.nom}</strong><small>{user?.role.libelle}</small></span><ChevronDown size={15} /></summary>
            <div className="profile-menu"><button type="button" onClick={() => void logout()}><LogOut size={16} /> Se déconnecter</button></div>
          </details>
        </div>
      </header>
      <main id="contenu" className="content" tabIndex={-1}><Outlet /></main>
    </div>
  </div>
}
