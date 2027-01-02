import { guideFor } from '../help/guides'
import { useEffect, useState } from 'react'
import { Link, Outlet, useLocation, useNavigate } from 'react-router-dom'
import { useCart } from './ShopCart'
import { ShopDataProvider } from '../../components/shop/ShopDataProvider'
import { useShopData } from '../../components/shop/data'
import { FolderAccordion, FolderNav } from '../../components/shop/FolderNav'
import { CartIcon } from '../../components/shop/icons'
import { useSession } from '../../app/session'
import { STAFF_GROUPS, STAFF_PAGES, type StaffGroup } from '../../app/staffPages'
import { Mascot } from '../../components/Mascot'
import { LangSwitcher } from '../../components/LangSwitcher'
import { ThemeToggle } from '../../components/ThemeToggle'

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

/** Staff area (E8 R5): the shop header plus the staff section bar. The page keeps the staff
 * theme (light or dark, `.s7-staff`); the header stays dark like the public site. Not sticky,
 * so pages with their own sticky panels (POS cart, calendar editor) keep working. */
export function StaffShell({ children }: { children: React.ReactNode }) {
  return (
    <ShopDataProvider>
      <div className="s7-staff min-h-screen bg-gray-50 dark:s7-backdrop dark:text-gray-100 flex flex-col">
        <div className="dark text-gray-200"><ShopHeader staff /></div>
        <ScrollOnNavigate />
        <main className="flex-1 w-full">{children}</main>
      </div>
    </ShopDataProvider>
  )
}

/** An employee opening an owner page (E8 R2.4). */
export function NoAccess({ customer = false }: { customer?: boolean }) {
  return (
    <div className="p-10 flex flex-col sm:flex-row items-center gap-8 max-w-3xl">
      <Mascot pose="tableflip" className="w-40" />
      <div>
        <p className="font-s7-mono text-xs tracking-[0.3em] uppercase text-s7-pink mb-2">{customer ? '// solo personal de la tienda' : '// solo el dueño'}</p>
        <h1 className="text-2xl font-bold">No tienes acceso a esta página</h1>
        <p className="text-gray-500 mt-2">{customer ? 'Esta sección es para el personal de Sector Seven. Tus pedidos, crédito y puntos están en tu cuenta.' : 'Pídele al dueño que lo revise contigo, o vuelve al resumen.'}</p>
        <Link to={customer ? '/cuenta' : '/tienda'} className="inline-block mt-5 bg-s7-violet text-white font-semibold px-5 py-2 s7-cut-sm">{customer ? 'Ir a mi cuenta' : 'Ir al resumen'}</Link>
      </div>
    </div>
  )
}

function groupOf(pathname: string): StaffGroup {
  const path = pathname.replace(/\/+$/, '')
  return STAFF_PAGES.find(p => p.path === path)?.group ?? 'inicio'
}

/** Staff section bar: group tabs, and the active group's pages underneath (one click to any page). */
function StaffBar() {
  const { isOwner } = useSession()
  const { pathname } = useLocation()
  const current = groupOf(pathname)
  const [group, setGroup] = useState<StaffGroup>(current)
  useEffect(() => { setGroup(current) }, [current]) // eslint-disable-line react-hooks/set-state-in-effect
  const pages = (g: StaffGroup) => STAFF_PAGES.filter(p => p.group === g && (!p.owner || isOwner))
  const here = pathname.replace(/\/+$/, '')
  const help = guideFor(pathname)
  const tab = (on: boolean) => `s7-folder-tab flex items-center gap-2 px-4 py-2 border border-b-0 whitespace-nowrap transition-colors ${on ? 'bg-s7-panel border-s7-line text-white' : 'border-transparent text-gray-300 hover:text-white'}`
  return (
    <div className="border-t border-s7-line">
      <div className="max-w-7xl mx-auto px-4 flex items-end gap-1 pt-2 text-sm overflow-x-auto">
        <Link to="/tienda" className={tab(here === '/tienda')} aria-expanded={here === '/tienda'}>📊 Resumen</Link>
        {STAFF_GROUPS.map(g => pages(g.id).length > 0 && (
          <button key={g.id} onClick={() => setGroup(g.id)} aria-expanded={group === g.id} className={tab(group === g.id)}>
            <span>{g.icon}</span>{g.label}{current === g.id && group !== g.id && <span className="w-1.5 h-1.5 rounded-full bg-s7-neon" />}
          </button>
        ))}
        <span className="ml-auto flex items-center gap-3 pb-2 pl-4 text-xs text-gray-400 whitespace-nowrap">
          <Link to={`/tienda/ayuda${help && here !== '/tienda/ayuda' ? `?g=${help.slug}` : ''}`} title={help ? `Ayuda: ${help.title}` : 'Ayuda'}
                className={`flex items-center gap-1 px-2 py-0.5 rounded-full border ${here === '/tienda/ayuda' ? 'border-s7-neon text-white' : 'border-s7-line hover:text-white hover:border-s7-neon'}`}>
            <span aria-hidden className="font-bold">?</span> Ayuda</Link>
          <Link to="/" className="hover:text-white">Ver tienda ↗</Link>
          <a href="/kiosk" className="hover:text-white">Modo kiosko</a>
          <LangSwitcher /><ThemeToggle />
        </span>
      </div>
      {group !== 'inicio' && (
        <div key={group} className="bg-s7-panel border-t border-s7-line s7-folder-panel">
          <nav className="max-w-7xl mx-auto px-4 py-2 flex gap-1 overflow-x-auto text-sm">
            {pages(group).map((p, i) => (
              <Link key={p.path} to={p.path} style={{ animationDelay: `${30 + i * 25}ms` }}
                className={`s7-folder-item whitespace-nowrap px-3 py-1.5 s7-cut-sm transition-colors ${here === p.path ? 'bg-s7-violet text-white' : 'text-gray-300 hover:bg-s7-line/50 hover:text-white'}`}>
                {p.icon} {p.label}
              </Link>
            ))}
          </nav>
        </div>
      )}
    </div>
  )
}

function ShopHeader({ staff = false }: { staff?: boolean }) {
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
    <header className={`${staff ? 'relative' : 'sticky top-0'} z-40 bg-s7-ink/90 backdrop-blur border-b border-s7-line`}>
      {!staff && <div className="bg-s7-violet text-white text-center font-s7-mono text-[11px] tracking-widest uppercase py-1.5 px-4">
        Aparta en línea y recoge en tienda · Compramos tus cartas
      </div>}
      <div className="max-w-7xl mx-auto px-4 h-16 flex items-center gap-4">
        {!staff && <button className="md:hidden text-2xl text-s7-neon" onClick={() => setMenu(m => !m)} aria-label="Menú">☰</button>}
        <Link to="/" className="shrink-0" aria-label="Sector Seven, inicio">
          <img src="/brand/s77-light.png" alt="Sector Seven" className="h-11 w-auto" />
        </Link>
        {staff && <span className="font-s7-mono text-[10px] tracking-[0.3em] uppercase text-s7-cyan">// staff</span>}
        <form onSubmit={search} className={`flex-1 max-w-xl ${staff ? 'hidden' : 'hidden sm:flex'}`}>
          <input value={q} onChange={e => setQ(e.target.value)} placeholder="Busca una carta, un sobre, un juego…"
                 className="w-full bg-s7-night border border-s7-line focus:border-s7-violet outline-none px-4 py-2 text-sm text-white placeholder:text-gray-500 s7-cut-sm" />
          <button className="-ml-px px-4 bg-s7-violet hover:bg-s7-neon hover:text-s7-ink text-white text-sm font-semibold s7-cut-sm">Buscar</button>
        </form>
        <nav className="ml-auto flex items-center gap-4 text-sm">
          {isStaff && <Link to="/tienda/caja" className="s7-cut-sm bg-s7-violet hover:bg-s7-neon hover:text-s7-ink text-white font-semibold px-3 py-1.5">Caja</Link>}
          {isStaff && !staff && <Link to="/tienda" className="hover:text-white hidden sm:block">Tienda</Link>}
          {staff && account && <span className="hidden sm:block text-gray-400 truncate max-w-48" title={account.email}>{account.name} · {account.role === 'owner' ? 'dueño' : 'staff'}</span>}
          {account?.type === 'customer' && <Link to="/cuenta" className="hover:text-white hidden sm:block">Mi cuenta</Link>}
          {account?.type === 'customer' && <Link to="/mis-pedidos" className="hover:text-white hidden sm:block">Mis pedidos</Link>}
          {account
            ? <button onClick={signOut} className="hover:text-white hidden sm:block" title={account.email}>Salir</button>
            : <Link to="/entrar" className="hover:text-white">Entrar</Link>}
          {!staff && <Link to="/carrito" className="relative flex items-center gap-1 hover:text-white" aria-label={`Carrito, ${count} artículos`}>
            <CartIcon />
            {count > 0 && <span className="absolute -top-2 -right-3 min-w-5 h-5 px-1 bg-s7-pink text-s7-ink text-[11px] font-bold rounded-full flex items-center justify-center">{count}</span>}
          </Link>}
        </nav>
      </div>

      {/* Sections as folders: TCG, juegos de mesa, hobby, eventos (E8 R2.1). */}
      {staff ? <StaffBar /> : <div className="border-t border-s7-line"><FolderNav /></div>}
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
          <Link to="/juegos-de-mesa" className="block hover:text-white">Juegos de mesa</Link>
          <Link to="/ludoteca" className="block hover:text-white">Ludoteca</Link>
          <Link to="/taller" className="block hover:text-white">Taller 3D</Link>
          <Link to="/celebra" className="block hover:text-white">Celebra aquí</Link>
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
