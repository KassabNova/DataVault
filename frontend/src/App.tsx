import { BrowserRouter, Routes, Route, NavLink, Navigate, useLocation, useParams } from 'react-router-dom'
import { useState } from 'react'
import { useTranslation } from 'react-i18next'
import StoreLogo from './components/StoreLogo'
import './i18n'
import { LangSwitcher } from './components/LangSwitcher'
import { ThemeToggle } from './components/ThemeToggle'
import { ToastProvider } from './components/Toast'
import { ConfirmProvider } from './components/ConfirmDialog'
import Dashboard from './pages/Dashboard'
import Inventory from './pages/Inventory'
import Pos from './pages/pos/Pos'
import Products from './pages/products/Products'
import Orders from './pages/orders/Orders'
import Unsubscribe from './pages/shop/Unsubscribe'
import VerifyEmail from './pages/shop/VerifyEmail'
import MyAccount from './pages/shop/MyAccount'
import Events, { EventDetail } from './pages/shop/Events'
import Customers from './pages/customers/Customers'
import StockCounts from './pages/inventory/StockCounts'
import ImportCsv from './pages/inventory/ImportCsv'
import Buylist from './pages/buylist/Buylist'
import Reports from './pages/reports/Reports'
import SystemPage from './pages/system/SystemPage'
import ActivityLog from './pages/system/ActivityLog'
import SalesHistory from './pages/sales/SalesHistory'
import Shifts from './pages/sales/Shifts'
import Catalog from './pages/Catalog'
import Scanner from './pages/Scanner'
import ScanIntake from './pages/ScanIntake'
import Tournaments from './pages/Tournaments'
import StaffCalendar from './pages/events/StaffCalendar'
import Settings from './pages/Settings'
import Kiosk from './pages/Kiosk'
import ShopLayout from './pages/shop/ShopLayout'
import { CartProvider } from './pages/shop/ShopCart'
import ShopBrowse from './pages/shop/ShopBrowse'
import ShopHome from './pages/shop/ShopHome'
import ShopCard from './pages/shop/ShopCard'
import ShopCheckout from './pages/shop/ShopCheckout'
import { OrderDetail, MyOrders } from './pages/shop/ShopOrders'
import { LegalPage, NotFound, ProductPage, VisitPage } from './pages/shop/PublicPages'
import Login, { SetPassword } from './pages/auth/Login'
import StaffUsers from './pages/StaffUsers'
import { useSession } from './app/session'
import { SessionProvider } from './app/SessionProvider'

function Sidebar() {
  const { t } = useTranslation()
  const { account, isOwner, signOut } = useSession()
  const [open, setOpen] = useState(false)

  const navSections = [
    { items: [
      { to: '/tienda', label: `📊 ${t('nav.dashboard')}` },
    ]},
    { items: [
      { to: '/inventory', label: '🗂️ Cartas sueltas' },
      { to: '/products', label: '🎁 Productos' },
      { to: '/inventory/counts', label: '🔢 Conteos' },
      { to: '/inventory/import', label: '📥 Importar' },
      { to: '/catalog', label: `🃏 ${t('nav.catalog')}` },
    ]},
    { items: [
      { to: '/sales', label: '💰 Caja' },
      { to: '/sales/history', label: '🧾 Ventas' },
      { to: '/sales/shifts', label: '🗄️ Cortes' },
      { to: '/orders', label: '📋 Pedidos' },
      { to: '/customers', label: '🧑 Clientes' },
      { to: '/buylist', label: '💸 Compras' },
    ]},
    { items: [
      { to: '/scanner', label: `📷 ${t('nav.scanner')}` },
      { to: '/scan-intake', label: '📠 Intake' },
      { to: '/tienda/eventos', label: '📅 Eventos' },
      { to: '/tournaments', label: '🏆 Torneos' },
    ]},
    { items: [
      ...(isOwner ? [{ to: '/reports', label: '📈 Reportes' }] : []),
      { to: '/system', label: '🩺 Sistema' },
      ...(isOwner ? [{ to: '/activity', label: '🕘 Actividad' }] : []),
      { to: '/settings', label: '⚙️ Configuración' },
      ...(isOwner ? [{ to: '/usuarios', label: '👥 Usuarios' }] : []),
    ]},
  ]

  return (
    <>
      <button onClick={() => setOpen(true)} className="md:hidden fixed top-3 left-3 z-50 bg-s7-violet text-white p-2 s7-cut-sm">☰</button>
      {open && <div className="fixed inset-0 bg-black/40 z-40 md:hidden" onClick={() => setOpen(false)} />}

      <nav className={`fixed md:static z-50 w-56 bg-s7-ink border-r border-s7-line text-white min-h-screen p-4 flex flex-col transition-transform md:translate-x-0 ${open ? 'translate-x-0' : '-translate-x-full md:translate-x-0'}`}>
        <h1 className="mb-2 mt-2 px-3 text-white"><StoreLogo className="w-full" /></h1>
        <p className="px-3 mb-5 font-s7-mono text-[9px] tracking-[0.3em] text-s7-cyan uppercase">// staff</p>

        <div className="flex flex-col gap-0.5 flex-1">
          {navSections.map((section, si) => (
            <div key={si} className={si > 0 ? 'mt-3 pt-3 border-t border-s7-line' : ''}>
              {section.items.map(({ to, label }) => (
                <NavLink key={to} to={to} end onClick={() => setOpen(false)}
                  className={({ isActive }) => `px-3 py-1.5 text-sm block s7-cut-sm transition-colors ${isActive ? 'bg-s7-violet text-white' : 'text-gray-300 hover:bg-s7-panel hover:text-white'}`}
                >{label}</NavLink>
              ))}
            </div>
          ))}
        </div>

        {/* Quick links to other views */}
        <div className="text-[10px] text-gray-500 space-y-1 mb-3">
          <a href="/" className="block hover:text-gray-300">→ Tienda online</a>
          <a href="/kiosk" className="block hover:text-gray-300">→ Modo kiosko</a>
        </div>

        <div className="text-xs mb-3 px-1">
          {account
            ? <div className="flex items-center justify-between gap-2"><span className="truncate text-gray-300" title={account.email}>{account.name} · {account.role === 'owner' ? 'dueño' : account.role === 'employee' ? 'staff' : 'cliente'}</span><button onClick={signOut} className="text-s7-neon hover:text-white">Salir</button></div>
            : null}
        </div>

        <div className="pt-3 border-t border-s7-line flex items-center justify-between">
          <LangSwitcher />
          <ThemeToggle />
        </div>
      </nav>
    </>
  )
}

/** Keeps the query string and fills `:id` from the old path. */
function LegacyRedirect({ to }: { to: string }) {
  const { search } = useLocation()
  const params = useParams()
  return <Navigate to={to.replace(':id', params.id ?? '') + search} replace />
}

const STAFF_PATHS = ['/tienda', '/tienda/eventos', '/inventory', '/products', '/inventory/counts', '/inventory/import', '/catalog', '/sales',
  '/orders', '/customers', '/sales/history', '/sales/shifts', '/buylist', '/scanner', '/scan-intake', '/tournaments', '/settings',
  '/reports', '/system', '/activity', '/usuarios']

function StaffLayout() {
  const { ready, isStaff } = useSession()
  const location = useLocation()
  // Anything that isn't a staff page is a 404 for everyone (not a login prompt).
  if (!STAFF_PATHS.includes(location.pathname.replace(/\/+$/, '') || '/')) {
    return <Routes><Route element={<ShopLayout />}><Route path="*" element={<NotFound />} /></Route></Routes>
  }
  if (!ready) return <div className="dark s7-backdrop min-h-screen" />
  if (!isStaff) return <Navigate to={`/entrar?from=${encodeURIComponent(location.pathname + location.search)}`} replace />
  return (
    <div className="s7-staff flex min-h-screen bg-gray-50 dark:s7-backdrop dark:text-gray-100">
      <Sidebar />
      <main className="flex-1 md:ml-0">
        <Routes>
          <Route path="/tienda" element={<Dashboard />} />
          <Route path="/inventory" element={<Inventory />} />
          <Route path="/products" element={<Products />} />
          <Route path="/inventory/counts" element={<StockCounts />} />
          <Route path="/inventory/import" element={<ImportCsv />} />
          <Route path="/catalog" element={<Catalog />} />
          <Route path="/sales" element={<Pos />} />
          <Route path="/orders" element={<Orders />} />
          <Route path="/customers" element={<Customers />} />
          <Route path="/sales/history" element={<SalesHistory />} />
          <Route path="/sales/shifts" element={<Shifts />} />
          <Route path="/buylist" element={<Buylist />} />
          <Route path="/scanner" element={<Scanner />} />
          <Route path="/scan-intake" element={<ScanIntake />} />
          <Route path="/tournaments" element={<Tournaments />} />
          <Route path="/tienda/eventos" element={<StaffCalendar />} />
          <Route path="/settings" element={<Settings />} />
          <Route path="/reports" element={<Reports />} />
          <Route path="/system" element={<SystemPage />} />
          <Route path="/activity" element={<ActivityLog />} />
          <Route path="/usuarios" element={<StaffUsers />} />
        </Routes>
      </main>
    </div>
  )
}

export default function App() {
  return (
    <SessionProvider>
    <ToastProvider>
    <ConfirmProvider>
    <CartProvider>
    <BrowserRouter>
      <Routes>
        {/* Standalone views */}
        <Route path="/kiosk" element={<Kiosk />} />
        <Route path="/shop/login" element={<Navigate to="/entrar" replace />} />

        {/* Customer storefront */}
        {/* Login and password links use the shop's look */}
        <Route element={<ShopLayout />}>
          <Route path="/entrar" element={<Login />} />
          <Route path="/contrasena/:token" element={<SetPassword />} />
          <Route path="/baja" element={<Unsubscribe />} />
          <Route path="/verificar/:token" element={<VerifyEmail />} />
        </Route>

        {/* The public home page is the root for everyone (E8 R1). */}
        {/* Spanish paths (E8 R1.3); the old /shop/* paths redirect so bookmarks and emails keep working. */}
        <Route path="/" element={<ShopLayout />}>
          <Route index element={<ShopHome />} />
          <Route path="eventos" element={<Events />} />
          <Route path="eventos/:id" element={<EventDetail />} />
          <Route path="catalogo" element={<ShopBrowse />} />
          <Route path="carta" element={<ShopCard />} />
          <Route path="producto/:id" element={<ProductPage />} />
          <Route path="carrito" element={<ShopCheckout />} />
          <Route path="mis-pedidos" element={<MyOrders />} />
          <Route path="mis-pedidos/:id" element={<OrderDetail />} />
          <Route path="cuenta" element={<MyAccount />} />
          <Route path="visitanos" element={<VisitPage />} />
          <Route path="aviso-de-privacidad" element={<LegalPage doc="privacy" />} />
          <Route path="terminos" element={<LegalPage doc="terms" />} />
          <Route path="apartados" element={<LegalPage doc="pickup" />} />
        </Route>

        <Route path="/shop" element={<Navigate to="/" replace />} />
        <Route path="/shop/catalog" element={<LegacyRedirect to="/catalogo" />} />
        <Route path="/shop/card" element={<LegacyRedirect to="/carta" />} />
        <Route path="/shop/cart" element={<LegacyRedirect to="/carrito" />} />
        <Route path="/shop/orders" element={<LegacyRedirect to="/mis-pedidos" />} />
        <Route path="/shop/orders/:id" element={<LegacyRedirect to="/mis-pedidos/:id" />} />
        <Route path="/shop/cuenta" element={<LegacyRedirect to="/cuenta" />} />

        {/* Store management (staff) */}
        <Route path="/*" element={<StaffLayout />} />
      </Routes>
    </BrowserRouter>
    </CartProvider>
    </ConfirmProvider>
    </ToastProvider>
    </SessionProvider>
  )
}
