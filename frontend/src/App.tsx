import { TournamentLive, TournamentScreen } from './pages/shop/TournamentLive'
import { BrowserRouter, Routes, Route, Navigate, useLocation, useParams } from 'react-router-dom'
import './i18n'
import { ToastProvider } from './components/Toast'
import { ConfirmProvider } from './components/ConfirmDialog'
import Unsubscribe from './pages/shop/Unsubscribe'
import AlertRemove from './pages/shop/AlertRemove'
import VerifyEmail from './pages/shop/VerifyEmail'
import MyAccount from './pages/shop/MyAccount'
import Events, { EventDetail } from './pages/shop/Events'
import Kiosk from './pages/Kiosk'
import ShopLayout, { StaffShell, NoAccess } from './pages/shop/ShopLayout'
import { STAFF_PAGES } from './app/staffPages'
import { CartProvider } from './pages/shop/ShopCart'
import ShopBrowse from './pages/shop/ShopBrowse'
import ShopHome from './pages/shop/ShopHome'
import ShopCheckout from './pages/shop/ShopCheckout'
import { OrderDetail, MyOrders } from './pages/shop/ShopOrders'
import { LegalPage, NotFound, ProductPage, VisitPage } from './pages/shop/PublicPages'
import Taller from './pages/shop/Taller'
import CelebraPage from './pages/shop/Celebra'
import SearchHelp from './pages/shop/SearchHelp'
import CartaRoute from './pages/shop/CartaRoute'
import BrowseSealed from './pages/shop/BrowseSealed'
import BoardGames from './pages/shop/BoardGames'
import Ludoteca, { LudotecaGame } from './pages/shop/Ludoteca'
import Vende from './pages/shop/Vende'
import ConditionGuide from './pages/shop/ConditionGuide'
import Login, { SetPassword } from './pages/auth/Login'
import { useSession } from './app/session'
import { SessionProvider } from './app/SessionProvider'

/** Keeps the query string and fills `:id` from the old path. */
function LegacyRedirect({ to }: { to: string }) {
  const { search } = useLocation()
  const params = useParams()
  return <Navigate to={to.replace(':id', params.id ?? '') + search} replace />
}

function StaffLayout() {
  const { ready, isStaff, isOwner, account } = useSession()
  const location = useLocation()
  const path = location.pathname.replace(/\/+$/, '') || '/'
  const page = STAFF_PAGES.find(p => p.path === path)
  const legacy = STAFF_PAGES.find(p => p.old === path)
  if (legacy) return <Navigate to={legacy.path + location.search + location.hash} replace />
  // Anything that isn't a staff page is a 404 for everyone (not a login prompt).
  if (!page) return <Routes><Route element={<ShopLayout />}><Route path="*" element={<NotFound />} /></Route></Routes>
  if (!ready) return <div className="dark s7-backdrop min-h-screen" />
  if (!isStaff && account?.type === 'customer') return <Routes><Route element={<ShopLayout />}><Route path="*" element={<NoAccess customer />} /></Route></Routes>
  if (!isStaff) return <Navigate to={`/entrar?from=${encodeURIComponent(location.pathname + location.search)}`} replace />
  return <StaffShell>{page.owner && !isOwner ? <NoAccess /> : page.element}</StaffShell>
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
        {/* Store TV screen (E3 R7): full screen, no shop chrome, no login */}
        <Route path="/torneo/:code/pantalla" element={<TournamentScreen />} />

        {/* Login and password links use the shop's look */}
        <Route element={<ShopLayout />}>
          <Route path="/entrar" element={<Login />} />
          <Route path="/contrasena/:token" element={<SetPassword />} />
          <Route path="/baja" element={<Unsubscribe />} />
          <Route path="/avisos/quitar" element={<AlertRemove />} />
          <Route path="/verificar/:token" element={<VerifyEmail />} />
        </Route>

        {/* The public home page is the root for everyone (E8 R1). */}
        {/* Spanish paths (E8 R1.3); the old /shop/* paths redirect so bookmarks and emails keep working. */}
        <Route path="/" element={<ShopLayout />}>
          <Route index element={<ShopHome />} />
          <Route path="eventos" element={<Events />} />
          <Route path="eventos/:id" element={<EventDetail />} />
          <Route path="torneo/:code" element={<TournamentLive />} />
          <Route path="catalogo" element={<ShopBrowse />} />
          <Route path="carta" element={<CartaRoute />} />
          <Route path="carta/*" element={<CartaRoute />} />
          <Route path="sellado" element={<BrowseSealed />} />
          <Route path="sellado/*" element={<BrowseSealed />} />
          <Route path="producto/*" element={<ProductPage />} />
          <Route path="carrito" element={<ShopCheckout />} />
          <Route path="mis-pedidos" element={<MyOrders />} />
          <Route path="mis-pedidos/:id" element={<OrderDetail />} />
          <Route path="cuenta" element={<MyAccount />} />
          <Route path="visitanos" element={<VisitPage />} />
          <Route path="taller" element={<Taller />} />
          <Route path="celebra" element={<CelebraPage />} />
          <Route path="ayuda/busqueda" element={<SearchHelp />} />
          <Route path="juegos-de-mesa" element={<BoardGames />} />
          <Route path="vende" element={<Vende />} />
          <Route path="condiciones" element={<ConditionGuide />} />
          <Route path="ludoteca" element={<Ludoteca />} />
          <Route path="ludoteca/:slug" element={<LudotecaGame />} />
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
