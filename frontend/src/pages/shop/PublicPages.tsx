// Public pages (E8 R4): product detail for non-card items, Visítanos, legal texts and 404.
import { useEffect, useState } from 'react'
import { Link, useNavigate, useParams } from 'react-router-dom'
import { api } from '../../services/api'
import { CATEGORY_LABEL, gameStyle, money, toCartItem, useShopData, type ShopItem } from '../../components/shop/data'
import { SectionHeading, StockNote } from '../../components/shop/ui'
import { CategoryIcon } from '../../components/shop/icons'
import { Mascot } from '../../components/Mascot'
import { useToast } from '../../components/Toast'
import { useCart } from './ShopCart'

const panel = 's7-cut-sm bg-s7-panel/80 border border-s7-line'
const btn = 's7-cut-sm bg-s7-violet hover:bg-s7-neon hover:text-s7-ink text-white font-semibold px-6 py-3 transition-colors disabled:opacity-40'

/** /producto/:id — sealed, board game, accessory or hobby item. Cards have /carta. */
export function ProductPage() {
  const params = useParams()
  const rest = (params['*'] ?? params.id ?? '').replace(/^\/+|\/+$/g, '')
  const navigate = useNavigate()
  const [p, setP] = useState<(ShopItem & { description?: string | null; made_to_order?: boolean; lead_time_days?: number | null }) | null | false>(null)
  const { addItem } = useCart()
  const toast = useToast()
  useEffect(() => {
    // /producto/123 (old) or /producto/<category>/<name> and /producto/<game>/<set>/<name> (E13)
    const req = /^\d+$/.test(rest) ? api.get(`/public/shop/products/${rest}`) : api.get('/public/shop/products/by-slug', { params: { slug: rest } })
    req.then(r => { setP(r.data); if (/^\d+$/.test(rest) && r.data.slug) navigate(`/producto/${r.data.slug}`, { replace: true }) }).catch(() => setP(false))
  }, [rest, navigate])
  if (p === null) return <p className="py-16 text-gray-400">Cargando…</p>
  if (p === false) return <NotFound what="ese producto" />
  const g = gameStyle(p.game_id)
  return (
    <div className="grid md:grid-cols-2 gap-8 py-6">
      <div className={`${panel} aspect-square flex items-center justify-center p-6`}>
        {p.image_url ? <img src={p.image_url} alt={p.name} className="max-h-full object-contain" />
          : <CategoryIcon id={p.product_type ?? 'sealed'} className="w-32 h-32 text-s7-neon" />}
      </div>
      <div>
        <p className="text-sm text-gray-400 flex gap-2">
          <Link to="/catalogo" className="hover:text-white">Catálogo</Link><span>/</span>
          <Link to={`/catalogo?type=${p.product_type}`} className="hover:text-white">{CATEGORY_LABEL[p.product_type ?? ''] ?? p.product_type}</Link>
          {p.game_id && <><span>/</span><Link to={`/catalogo?game=${p.game_id}`} style={{ color: g.accent }}>{g.short}</Link></>}
        </p>
        <h1 className="text-3xl font-bold text-white mt-2">{p.name}</h1>
        <p className="text-3xl font-bold text-white mt-4">{money(p.price)}</p>
        <p className="text-xs text-gray-400">IVA incluido · apártalo en línea y págalo al recoger</p>
        <div className="mt-2">{p.made_to_order && p.available < 1
          ? <span className="text-sm text-s7-lime">Sobre pedido{p.lead_time_days ? ` · unos ${p.lead_time_days} días` : ''}</span>
          : <StockNote available={p.available} />}</div>
        {p.description && <p className="text-gray-300 mt-4 whitespace-pre-line">{p.description}</p>}
        {p.made_to_order && p.available < 1
          ? <Link to="/taller#pedido" className={`${btn} mt-6 inline-block`}>Pedir en el Taller</Link>
          : <button disabled={p.available < 1} onClick={() => { addItem(toCartItem(p)); toast('Agregado al carrito') }} className={`${btn} mt-6`}>
              {p.available < 1 ? 'Agotado' : 'Agregar al carrito'}
            </button>}
        <p className="text-sm text-gray-400 mt-6"><Link to="/apartados" className="text-s7-neon hover:underline">Cómo funcionan los apartados →</Link></p>
      </div>
    </div>
  )
}

/** /visitanos — address, hours, map, contact (store_* settings) and how pickups work. */
export function VisitPage() {
  const { data: { store } } = useShopData()
  const [legal, setLegal] = useState<{ pickup: string } | null>(null)
  useEffect(() => { api.get('/public/shop/legal').then(r => setLegal(r.data)).catch(() => {}) }, [])
  return (
    <div className="py-6 space-y-10">
      <div className="grid md:grid-cols-[1fr_auto] gap-8 items-start">
        <div>
          <SectionHeading kicker="ven a jugar" title="VISITANOS" />
          <dl className="grid sm:grid-cols-2 gap-4 text-sm">
            <div className={`${panel} p-4`}><dt className="text-gray-400">Dirección</dt><dd className="text-white mt-1">{store.address || 'Pronto publicamos la dirección.'}</dd></div>
            <div className={`${panel} p-4`}><dt className="text-gray-400">Horario</dt><dd className="text-white mt-1 whitespace-pre-line font-s7-mono">{store.hours || 'Pregúntanos por WhatsApp.'}</dd></div>
          </dl>
          <div className="flex flex-wrap gap-3 mt-4">
            {store.maps_url && <a href={store.maps_url} target="_blank" rel="noreferrer" className={btn}>Cómo llegar</a>}
            {store.whatsapp && <a href={`https://wa.me/${store.whatsapp}?text=${encodeURIComponent('Hola Sector Seven, tengo una pregunta')}`} target="_blank" rel="noreferrer"
              className="s7-cut-sm border border-s7-cyan text-s7-cyan px-6 py-3 font-semibold hover:bg-s7-cyan hover:text-s7-ink">WhatsApp</a>}
            {store.phone && <a href={`tel:${store.phone}`} className="s7-cut-sm border border-s7-line px-6 py-3 hover:border-s7-neon">Llamar {store.phone}</a>}
            {store.instagram && <a href={`https://instagram.com/${store.instagram}`} target="_blank" rel="noreferrer" className="s7-cut-sm border border-s7-line px-6 py-3 hover:border-s7-neon">@{store.instagram}</a>}
          </div>
        </div>
        <Mascot pose="welcome" className="w-44 hidden md:block" />
      </div>
      <section className="grid md:grid-cols-3 gap-4">
        <div className={`${panel} p-5`}><h2 className="text-white font-semibold mb-2">Apartados</h2><p className="text-sm text-gray-300 whitespace-pre-line">{legal?.pickup ?? '…'}</p>
          <Link to="/apartados" className="text-sm text-s7-neon mt-2 inline-block">Política completa →</Link></div>
        <div className={`${panel} p-5`}><h2 className="text-white font-semibold mb-2">Compramos tus cartas</h2><p className="text-sm text-gray-300">Tráelas a la tienda: te ofrecemos efectivo o más en crédito de tienda.</p></div>
        <div className={`${panel} p-5`}><h2 className="text-white font-semibold mb-2">Juega en tienda</h2><p className="text-sm text-gray-300">Torneos cada semana, mesas para jugar y eventos privados.</p>
          <Link to="/eventos" className="text-sm text-s7-neon mt-2 inline-block">Ver la cartelera →</Link></div>
      </section>
    </div>
  )
}

const LEGAL = {
  privacy: { title: 'AVISO DE PRIVACIDAD', kicker: 'tus datos' },
  terms: { title: 'TERMINOS', kicker: 'programa de puntos y crédito' },
  pickup: { title: 'APARTADOS', kicker: 'pedidos en línea' },
} as const

/** /aviso-de-privacidad, /terminos, /apartados — owner-editable texts from Configuración. */
export function LegalPage({ doc }: { doc: keyof typeof LEGAL }) {
  const [texts, setTexts] = useState<Record<string, string> | null>(null)
  useEffect(() => { api.get('/public/shop/legal').then(r => setTexts(r.data)).catch(() => setTexts({})) }, [])
  const meta = LEGAL[doc]
  return (
    <article className="py-6 max-w-3xl">
      <SectionHeading kicker={meta.kicker} title={meta.title} />
      <p className="text-gray-300 whitespace-pre-line leading-relaxed">{texts === null ? 'Cargando…' : texts[doc] || 'Pronto publicamos este texto.'}</p>
      {doc === 'terms' && texts?.terms_version && <p className="text-xs text-gray-500 mt-4">Versión {texts.terms_version}</p>}
      <p className="text-sm text-gray-400 mt-8 flex flex-wrap gap-4">
        {doc !== 'privacy' && <Link to="/aviso-de-privacidad" className="hover:text-white">Aviso de privacidad</Link>}
        {doc !== 'terms' && <Link to="/terminos" className="hover:text-white">Términos</Link>}
        {doc !== 'pickup' && <Link to="/apartados" className="hover:text-white">Apartados</Link>}
      </p>
    </article>
  )
}

/** 404 with the table-flip mascot (DESIGN.md: errors and "no encontramos nada"). */
export function NotFound({ what = 'esa página' }: { what?: string }) {
  return (
    <div className="py-16 flex flex-col sm:flex-row items-center gap-8 max-w-3xl mx-auto">
      <Mascot pose="tableflip" className="w-48" />
      <div>
        <p className="font-s7-mono text-xs tracking-[0.3em] uppercase text-s7-pink mb-2">// error 404</p>
        <h1 className="text-3xl font-bold text-white">No encontramos {what}.</h1>
        <p className="text-gray-300 mt-2">Quizá cambió de lugar o ya no está disponible.</p>
        <div className="flex flex-wrap gap-3 mt-6">
          <Link to="/" className={btn}>Ir al inicio</Link>
          <Link to="/catalogo" className="s7-cut-sm border border-s7-line px-6 py-3 hover:border-s7-neon">Ver el catálogo</Link>
        </div>
      </div>
    </div>
  )
}
