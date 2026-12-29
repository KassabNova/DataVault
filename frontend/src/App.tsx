import { BrowserRouter, Routes, Route, NavLink, Link } from 'react-router-dom'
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
import Sales from './pages/Sales'
import Catalog from './pages/Catalog'
import Scanner from './pages/Scanner'
import ScanIntake from './pages/ScanIntake'
import Tournaments from './pages/Tournaments'
import Settings from './pages/Settings'
import Kiosk from './pages/Kiosk'
import ShopLayout from './pages/shop/ShopLayout'
import { CartProvider } from './pages/shop/ShopCart'
import ShopBrowse from './pages/shop/ShopBrowse'
import ShopHome from './pages/shop/ShopHome'
import ShopCard from './pages/shop/ShopCard'
import ShopCheckout from './pages/shop/ShopCheckout'
import { OrderDetail, MyOrders } from './pages/shop/ShopOrders'

// Lazy placeholder for pages we'll build out
function Placeholder({ title }: { title: string }) {
  return <div className="p-8"><h2 className="text-2xl font-bold">{title}</h2><p className="text-gray-500 mt-2">En construcción...</p></div>
}

function Sidebar() {
  const { t } = useTranslation()
  const [open, setOpen] = useState(false)

  const navSections = [
    { items: [
      { to: '/', label: `📊 ${t('nav.dashboard')}` },
    ]},
    { items: [
      { to: '/inventory', label: `📦 ${t('nav.inventory')}` },
      { to: '/products', label: '🎁 Productos' },
      { to: '/catalog', label: `🃏 ${t('nav.catalog')}` },
    ]},
    { items: [
      { to: '/sales', label: `💰 ${t('nav.sales')}` },
      { to: '/orders', label: '📋 Pedidos' },
      { to: '/buylist', label: '💸 Compras' },
    ]},
    { items: [
      { to: '/scanner', label: `📷 ${t('nav.scanner')}` },
      { to: '/scan-intake', label: '📠 Intake' },
      { to: '/tournaments', label: '🏆 Torneos' },
    ]},
    { items: [
      { to: '/settings', label: '⚙️ Configuración' },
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
                <NavLink key={to} to={to} onClick={() => setOpen(false)}
                  className={({ isActive }) => `px-3 py-1.5 text-sm block s7-cut-sm transition-colors ${isActive ? 'bg-s7-violet text-white' : 'text-gray-300 hover:bg-s7-panel hover:text-white'}`}
                >{label}</NavLink>
              ))}
            </div>
          ))}
        </div>

        {/* Quick links to other views */}
        <div className="text-[10px] text-gray-500 space-y-1 mb-3">
          <a href="/shop" className="block hover:text-gray-300">→ Tienda online</a>
          <a href="/kiosk" className="block hover:text-gray-300">→ Modo kiosko</a>
        </div>

        <div className="pt-3 border-t border-s7-line flex items-center justify-between">
          <LangSwitcher />
          <ThemeToggle />
        </div>
      </nav>
    </>
  )
}

function StaffLayout() {
  return (
    <div className="s7-staff flex min-h-screen bg-gray-50 dark:s7-backdrop dark:text-gray-100">
      <Sidebar />
      <main className="flex-1 md:ml-0">
        <Routes>
          <Route path="/" element={<Dashboard />} />
          <Route path="/inventory" element={<Inventory />} />
          <Route path="/products" element={<Placeholder title="Productos Sellados" />} />
          <Route path="/catalog" element={<Catalog />} />
          <Route path="/sales" element={<Sales />} />
          <Route path="/orders" element={<Placeholder title="Pedidos Online" />} />
          <Route path="/buylist" element={<Placeholder title="Compras / Trade-In" />} />
          <Route path="/scanner" element={<Scanner />} />
          <Route path="/scan-intake" element={<ScanIntake />} />
          <Route path="/tournaments" element={<Tournaments />} />
          <Route path="/settings" element={<Settings />} />
        </Routes>
      </main>
    </div>
  )
}

// Simple login page for shop
function ShopLogin() {
  return (
    <div className="dark s7-backdrop min-h-screen flex items-center justify-center p-4 text-gray-200">
      <div className="s7-cut bg-s7-panel border border-s7-line p-8 w-full max-w-sm text-center">
        <img src="/brand/s77-light.png" alt="Sector Seven" className="h-14 mx-auto mb-6" />
        <p className="text-sm text-gray-400 mb-6">Inicia sesión o <Link to="/shop/cart" className="text-s7-neon hover:text-white">continúa al carrito</Link> para crear tu cuenta.</p>
        <Link to="/shop" className="block s7-cut-sm bg-s7-violet hover:bg-s7-neon hover:text-s7-ink text-white font-semibold py-2">Ir a la tienda</Link>
      </div>
    </div>
  )
}

export default function App() {
  return (
    <ToastProvider>
    <ConfirmProvider>
    <CartProvider>
    <BrowserRouter>
      <Routes>
        {/* Standalone views */}
        <Route path="/kiosk" element={<Kiosk />} />
        <Route path="/shop/login" element={<ShopLogin />} />

        {/* Customer storefront */}
        <Route path="/shop" element={<ShopLayout />}>
          <Route index element={<ShopHome />} />
          <Route path="catalog" element={<ShopBrowse />} />
          <Route path="card" element={<ShopCard />} />
          <Route path="cart" element={<ShopCheckout />} />
          <Route path="orders" element={<MyOrders />} />
          <Route path="orders/:id" element={<OrderDetail />} />
        </Route>

        {/* Store management (staff) */}
        <Route path="/*" element={<StaffLayout />} />
      </Routes>
    </BrowserRouter>
    </CartProvider>
    </ConfirmProvider>
    </ToastProvider>
  )
}
