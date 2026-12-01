import { Construction } from 'lucide-react'
import { Link, Navigate, Outlet, Route, Routes, useLocation } from 'react-router-dom'
import { useAuth } from './auth/AuthProvider'
import { AdminLayout, nav } from './layout/AdminLayout'
import { DashboardPage } from './pages/DashboardPage'
import { DeliveriesPage } from './pages/DeliveriesPage'
import { DeliveryDetailsPage } from './pages/DeliveryDetailsPage'
import { CreateDeliveryPage, EditDeliveryPage } from './pages/CreateDeliveryPage'
import { AddressesPage, CustomersPage } from './pages/CustomersPage'
import { ResourcesPage } from './pages/ResourcesPage'
import { MissionPage, MissionsPage } from './pages/MissionsPage'
import { LoginPage } from './pages/LoginPage'

function Protected() {
  const { user, logout } = useAuth()
  const location = useLocation()
  if (!user) return <Navigate to="/connexion" replace state={{ from: location.pathname + location.search }} />
  if (!['ADMIN', 'MANAGER', 'DRIVER'].includes(user.role.code)) {
    return <main className="standalone"><h1>Accès réservé</h1><p>Ce rôle ne dispose pas d’un espace web.</p>
      <button className="button primary" onClick={() => void logout()}>Se déconnecter</button></main>
  }
  return <Outlet />
}

function RoleGate({ role }: { role: 'staff' | 'driver' }) {
  const code = useAuth().user?.role.code
  const driver = code === 'DRIVER'
  if ((role === 'driver' && driver) || (role === 'staff' && (code === 'MANAGER' || code === 'ADMIN'))) return <Outlet />
  return <div className="panel state" role="alert"><strong>Accès réservé</strong>
    <p>{driver ? 'Les fonctions de gestion sont réservées au personnel.' : 'Les missions personnelles sont réservées aux chauffeurs.'}</p>
    <Link to={driver ? '/missions' : '/affectations'} className="button primary">{driver ? 'Mes missions' : 'Voir les affectations'}</Link>
  </div>
}

function Home() {
  return <Navigate to={useAuth().user?.role.code === 'DRIVER' ? '/missions' : '/tableau-de-bord'} replace />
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
        <Route index element={<Home />} />
        <Route element={<RoleGate role="staff" />}>
          <Route path="/tableau-de-bord" element={<DashboardPage />} />
          <Route path="/livraisons" element={<DeliveriesPage />} />
          <Route path="/livraisons/nouvelle" element={<CreateDeliveryPage />} />
          <Route path="/livraisons/:id/modifier" element={<EditDeliveryPage />} />
          <Route path="/livraisons/:id" element={<DeliveryDetailsPage />} />
          <Route path="/affectations" element={<DeliveriesPage key="assignments" assignments />} />
          <Route path="/clients" element={<CustomersPage />} />
          <Route path="/adresses" element={<AddressesPage />} />
          <Route path="/clients/:id/adresses" element={<AddressesPage />} />
          <Route path="/chauffeurs" element={<ResourcesPage kind="drivers" />} />
          <Route path="/vehicules" element={<ResourcesPage kind="vehicles" />} />
          {nav.filter(item => ['/suivi', '/rapports', '/notifications', '/audit'].includes(item.path)).map(item =>
            <Route path={item.path} key={item.path} element={<Placeholder title={item.label} adminOnly={item.adminOnly} />} />)}
        </Route>
        <Route element={<RoleGate role="driver" />}>
          <Route path="/missions" element={<MissionsPage />} />
          <Route path="/missions/:id" element={<MissionPage />} />
        </Route>
        <Route path="*" element={<Placeholder title="Page introuvable" />} />
      </Route>
    </Route>
  </Routes>
}
