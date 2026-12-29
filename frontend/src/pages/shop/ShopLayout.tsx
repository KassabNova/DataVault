import { useEffect, useState } from 'react'
import { Link, Outlet, useLocation, useNavigate } from 'react-router-dom'
import { useCart } from './ShopCart'
import { ShopDataProvider } from '../../components/shop/ShopDataProvider'
import { useShopData } from '../../components/shop/data'
import { FolderAccordion, FolderNav } from '../../components/shop/FolderNav'
import { CartIcon } from '../../components/shop/icons'
import { useSession } from '../../app/session'

export default function ShopLayout() {
  return (
    <ShopDataProvider>
      {/* `dark` so the cart, checkout and order pages use their dark styles inside the shop. */}
      <div className="dark s7-backdrop min-h-screen text-gray-200 flex flex-col">
        <ShopHeader />
        <ScrollOnNavigate />
        <main className="flex-1 w-full max-w-7xl mx-auto px-4 py-6">
          <Outlet />
        </main>
        <ShopFooter />
      </div>
    </ShopDataProvider>
  )
}

function ShopHeader() {
  const { items } = useCart()
  const navigate = useNavigate()
  const [q, setQ] = useState('')
  const [menu, setMenu] = useState(false)
  const { account, isStaff, signOut } = useSession()
  const count = items.reduce((n, i) => n + i.quantity, 0)

  const search = (e: React.FormEvent) => {
    e.preventDefault()
    navigate(`/catalogo${q.trim() ? `?q=${encodeURIComponent(q.trim())}` : ''}`)
    setMenu(false)
  }

  return (
    <header className="sticky top-0 z-40 bg-s7-ink/90 backdrop-blur border-b border-s7-line">
      <div className="bg-s7-violet text-white text-center font-s7-mono text-[11px] tracking-widest uppercase py-1.5 px-4">
        Aparta en línea y recoge en tienda · Compramos tus cartas
      </div>
      <div className="max-w-7xl mx-auto px-4 h-16 flex items-center gap-4">
        <button className="md:hidden text-2xl text-s7-neon" onClick={() => setMenu(m => !m)} aria-label="Menú">☰</button>
        <Link to="/" className="shrink-0" aria-label="Sector Seven, inicio">
          <img src="/brand/s77-light.png" alt="Sector Seven" className="h-11 w-auto" />
        </Link>
        <form onSubmit={search} className="flex-1 max-w-xl hidden sm:flex">
          <input value={q} onChange={e => setQ(e.target.value)} placeholder="Busca una carta, un sobre, un juego…"
                 className="w-full bg-s7-night border border-s7-line focus:border-s7-violet outline-none px-4 py-2 text-sm text-white placeholder:text-gray-500 s7-cut-sm" />
          <button className="-ml-px px-4 bg-s7-violet hover:bg-s7-neon hover:text-s7-ink text-white text-sm font-semibold s7-cut-sm">Buscar</button>
        </form>
        <nav className="ml-auto flex items-center gap-4 text-sm">
          {isStaff && <Link to="/sales" className="s7-cut-sm bg-s7-violet hover:bg-s7-neon hover:text-s7-ink text-white font-semibold px-3 py-1.5">Caja</Link>}
          {isStaff && <Link to="/tienda" className="hover:text-white hidden sm:block">Tienda</Link>}
          {account?.type === 'customer' && <Link to="/cuenta" className="hover:text-white hidden sm:block">Mi cuenta</Link>}
          {account?.type === 'customer' && <Link to="/mis-pedidos" className="hover:text-white hidden sm:block">Mis pedidos</Link>}
          {account
            ? <button onClick={signOut} className="hover:text-white hidden sm:block" title={account.email}>Salir</button>
            : <Link to="/entrar" className="hover:text-white">Entrar</Link>}
          <Link to="/carrito" className="relative flex items-center gap-1 hover:text-white" aria-label={`Carrito, ${count} artículos`}>
            <CartIcon />
            {count > 0 && <span className="absolute -top-2 -right-3 min-w-5 h-5 px-1 bg-s7-pink text-s7-ink text-[11px] font-bold rounded-full flex items-center justify-center">{count}</span>}
          </Link>
        </nav>
      </div>

      {/* Sections as folders: TCG, juegos de mesa, hobby, eventos (E8 R2.1). */}
      <div className="border-t border-s7-line">
        <FolderNav />
      </div>
      {menu && (
        <div className="md:hidden border-t border-s7-line max-w-7xl mx-auto px-4 py-2 text-sm max-h-[calc(100dvh-7rem)] overflow-y-auto overscroll-contain">
          <form onSubmit={search} className="sm:hidden flex my-2">
            <input value={q} onChange={e => setQ(e.target.value)} placeholder="Buscar…"
                   className="w-full bg-s7-night border border-s7-line px-3 py-2 text-sm text-white" />
          </form>
          <FolderAccordion onNavigate={() => setMenu(false)} />
          {account?.type === 'customer' && (
            <div className="flex gap-4 py-3 border-t border-s7-line">
              <Link to="/cuenta" onClick={() => setMenu(false)}>Mi cuenta</Link>
              <Link to="/mis-pedidos" onClick={() => setMenu(false)}>Mis pedidos</Link>
              <button onClick={() => { setMenu(false); signOut() }} className="ml-auto text-gray-400">Salir</button>
            </div>
          )}
        </div>
      )}
    </header>
  )
}

function ShopFooter() {
  const { data: { store } } = useShopData()
  return (
    <footer className="mt-16 border-t border-s7-line bg-s7-ink">
      <div className="max-w-7xl mx-auto px-4 py-10 grid gap-8 sm:grid-cols-3 text-sm">
        <div>
          <img src="/brand/wordmark-light.png" alt="Sector Seven" className="h-14 w-auto mb-3" />
          <p className="text-gray-400">{store.tagline}</p>
        </div>
        <div className="space-y-1">
          <p className="font-s7-mono text-xs uppercase tracking-widest text-s7-cyan mb-2">Tienda</p>
          <Link to="/catalogo?type=single" className="block hover:text-white">Singles</Link>
          <Link to="/eventos" className="block hover:text-white">Eventos y torneos</Link>
          <Link to="/catalogo?type=sealed" className="block hover:text-white">Sellado</Link>
          <Link to="/catalogo?type=accessory" className="block hover:text-white">Accesorios</Link>
          <Link to="/cuenta" className="block hover:text-white">Mi cuenta: puntos y crédito</Link>
          <Link to="/mis-pedidos" className="block hover:text-white">Mis pedidos</Link>
        </div>
        <div className="space-y-1">
          <p className="font-s7-mono text-xs uppercase tracking-widest text-s7-cyan mb-2">Visítanos</p>
          {store.address && <p>{store.address}</p>}
          {store.whatsapp && <a href={`https://wa.me/${store.whatsapp}`} className="block hover:text-white">WhatsApp</a>}
          {store.instagram && <a href={`https://instagram.com/${store.instagram}`} className="block hover:text-white">@{store.instagram}</a>}
          <Link to="/visitanos" className="block hover:text-white">Horario y ubicación</Link>
        </div>
      </div>
      <p className="text-center text-xs text-gray-500 pb-3 flex justify-center gap-4">
        <Link to="/aviso-de-privacidad" className="hover:text-white">Aviso de privacidad</Link>
        <Link to="/terminos" className="hover:text-white">Términos</Link>
        <Link to="/apartados" className="hover:text-white">Apartados</Link>
      </p>
      <p className="text-center font-s7-mono text-[10px] tracking-widest text-gray-600 pb-6">SECTORSEVEN.MX · PRECIOS EN MXN CON IVA INCLUIDO</p>
    </footer>
  )
}

/** New page: back to the top; a #hash link: scroll to that section once it has rendered. */
function ScrollOnNavigate() {
  const { pathname, hash } = useLocation()
  useEffect(() => {
    if (!hash) { window.scrollTo(0, 0); return }
    let tries = 0
    const t = window.setInterval(() => {
      const el = document.getElementById(hash.slice(1))
      if (el || ++tries > 20) { window.clearInterval(t); el?.scrollIntoView({ behavior: 'smooth' }) }
    }, 100)
    return () => window.clearInterval(t)
  }, [pathname, hash])
  return null
}
