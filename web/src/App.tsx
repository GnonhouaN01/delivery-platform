import { Construction } from 'lucide-react'
import { Navigate, Outlet, Route, Routes, useLocation } from 'react-router-dom'
import { useAuth } from './auth/AuthProvider'
import { AdminLayout, nav } from './layout/AdminLayout'
import { DashboardPage } from './pages/DashboardPage'
import { DeliveriesPage, DeliveryDetailsPage } from './pages/DeliveriesPage'
import { LoginPage } from './pages/LoginPage'

function Protected() {
  const { user, logout } = useAuth()
  const location = useLocation()
  if (!user) return <Navigate to="/connexion" replace state={{ from: location.pathname + location.search }} />
  if (user.role.code !== 'ADMIN' && user.role.code !== 'MANAGER') {
    return <main className="standalone"><h1>Accès réservé</h1><p>L’espace web est réservé aux administrateurs et gestionnaires.</p>
      <button className="button primary" onClick={() => void logout()}>Se déconnecter</button></main>
  }
  return <Outlet />
}

function Placeholder({ title, adminOnly }: { title: string; adminOnly?: boolean }) {
  const { user } = useAuth()
  return <><div className="page-heading"><h1>{title}</h1></div><div className="panel state">
    {adminOnly && user?.role.code !== 'ADMIN' ? <strong>Accès réservé aux administrateurs.</strong> :
      <><Construction size={30} /><strong>Page en préparation</strong><span>Ce module sera disponible dans un prochain lot.</span></>}
  </div></>
}

export function App() {
  return <Routes>
    <Route path="/connexion" element={<LoginPage />} />
    <Route element={<Protected />}>
      <Route element={<AdminLayout />}>
        <Route index element={<Navigate to="/tableau-de-bord" replace />} />
        <Route path="/tableau-de-bord" element={<DashboardPage />} />
        <Route path="/livraisons" element={<DeliveriesPage />} />
        <Route path="/livraisons/:id" element={<DeliveryDetailsPage />} />
        {nav.slice(2).map(item => <Route path={item.path} key={item.path} element={<Placeholder title={item.label} adminOnly={item.adminOnly} />} />)}
        <Route path="*" element={<Placeholder title="Page introuvable" />} />
      </Route>
    </Route>
  </Routes>
}
