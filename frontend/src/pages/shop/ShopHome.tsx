import { Link } from 'react-router-dom'
import { ExplodingText } from '../../components/exploding'
import { CATEGORY_BLURB, CATEGORY_LABEL, S7_COLORS, gameStyle, money, toCartItem, useShopData, type ShopItem } from '../../components/shop/data'
import { ProductCard, SectionHeading } from '../../components/shop/ui'
import { CategoryIcon } from '../../components/shop/icons'
import { useToast } from '../../components/Toast'
import { useCart } from './ShopCart'
import { DateTile } from './Events'

const HERO_CHIPS: [string, string][] = [
  ['/catalogo?folder=tcg', 'Singles'], ['/eventos', 'Torneos cada semana'], ['/ludoteca', 'Ludoteca'],
  ['/taller', 'Taller 3D'], ['/celebra', 'Celebra aquí'], ['/vende', 'Compramos tus cartas'],
]

/** Everything built for customers, so the home page says it (owner: the old tagline "felt very plain"). */
const FEATURES: { icon: string; title: string; text: string; to: string }[] = [
  { icon: 'reserve', title: 'Aparta en línea', text: 'Elige tus cartas o tu producto, apártalo y paga al recogerlo en tienda.', to: '/catalogo' },
  { icon: 'buylist', title: 'Compramos tus cartas', text: 'Cotiza en línea y tráelas a la tienda: efectivo o más en crédito.', to: '/vende' },
  { icon: 'points', title: 'Puntos y crédito que no vencen', text: 'Cada compra con tu cuenta suma puntos para canjear en caja.', to: '/cuenta' },
  { icon: 'alert', title: 'Avísame cuando llegue', text: '¿Está agotada? Pide un aviso y te mandamos un correo cuando llegue.', to: '/catalogo?folder=tcg' },
  { icon: 'events', title: 'Torneos y eventos', text: 'Torneos cada semana con inscripción en línea y resultados en vivo.', to: '/eventos' },
  { icon: 'board_game', title: 'Ludoteca', text: 'Juegos de mesa para jugar aquí con tus amigos. Pregunta por las reglas.', to: '/ludoteca' },
  { icon: 'printed_3d', title: 'Taller 3D', text: 'Piezas impresas a pedido para tu mesa de juego. Mándanos tu idea con fotos.', to: '/taller' },
  { icon: 'party', title: 'Celebra en el sector', text: 'Cumpleaños y grupos: aparta una zona para jugar y festejar.', to: '/celebra' },
]

export default function ShopHome() {
  const { data, loaded } = useShopData()
  const { addItem } = useCart()
  const toast = useToast()
  const add = (item: ShopItem) => { addItem(toCartItem(item)); toast(`${item.name} → carrito`) }
  const { store } = data

  return (
    <div className="space-y-16">
      {/* Hero */}
      <section className="relative overflow-hidden s7-cut bg-gradient-to-br from-s7-wall/60 via-s7-night to-s7-ink border border-s7-line s7-crosshairs">
        <div className="grid md:grid-cols-[1.2fr_1fr] items-center gap-6 px-6 sm:px-10 py-10 sm:py-14">
          <div>
            <p className="font-s7-mono text-xs tracking-[0.35em] text-s7-cyan uppercase mb-4">// TCG · juegos de mesa · torneos</p>
            <h1 className="text-white">
              <ExplodingText text={'SECTOR\nSEVEN'} colors={S7_COLORS} pulseOnMount stagger={45} rotate={90}
                             className="w-full max-w-lg h-auto s7-text-glow" label={store.display_name || 'Sector Seven'} />
            </h1>
            <p className="mt-6 text-lg text-gray-300 max-w-md">{store.tagline}</p>
            <ul className="mt-4 flex flex-wrap gap-2" aria-label="Lo que hay en Sector Seven">
              {HERO_CHIPS.map(([to, label]) => (
                <li key={to}><Link to={to} className="inline-block font-s7-mono text-[11px] uppercase tracking-wider border border-s7-line bg-s7-ink/60 text-gray-200 hover:border-s7-neon hover:text-white px-2.5 py-1">{label}</Link></li>
              ))}
            </ul>
            <div className="mt-8 flex flex-wrap gap-3">
              <Link to="/catalogo" className="s7-cut-sm s7-glow bg-s7-violet hover:bg-s7-neon hover:text-s7-ink text-white font-semibold px-6 py-3 transition-colors">
                Ver catálogo
              </Link>
              <a href="#torneos" className="s7-cut-sm border border-s7-neon text-s7-neon hover:bg-s7-neon hover:text-s7-ink font-semibold px-6 py-3 transition-colors">
                Torneos
              </a>
            </div>
          </div>
          <img src="/brand/mascot-card.webp" alt="La mascota de Sector Seven mostrando una carta"
               className="s7-float w-64 sm:w-80 md:w-full max-w-sm justify-self-center drop-shadow-[0_0_40px_rgba(93,0,255,0.45)]" />
        </div>
      </section>

      {/* Games */}
      <section>
        <SectionHeading kicker="elige tu juego" title="A QUE JUEGAS?" action={{ to: '/catalogo', label: 'Todo el catálogo' }} />
        <div className="grid grid-cols-2 sm:grid-cols-3 lg:grid-cols-4 gap-3">
          {data.games.map((g, i) => {
            const s = gameStyle(g.id)
            const total = g.singles + g.products
            return (
              <Link key={g.id} to={`/catalogo?game=${g.id}`}
                    className={`group relative s7-cut bg-s7-panel border border-s7-line hover:border-transparent p-5 min-h-36 flex flex-col justify-between overflow-hidden ${i === 0 ? 'sm:col-span-2 lg:row-span-2 lg:min-h-0' : ''}`}
                    style={{ boxShadow: `inset 0 -80px 80px -60px ${s.accent}33` }}>
                <span aria-hidden className={`absolute -right-2 -bottom-4 font-s7-mono font-black leading-none opacity-10 group-hover:opacity-25 transition-opacity ${i === 0 ? 'text-[9rem]' : 'text-6xl'}`} style={{ color: s.accent }}>{s.short}</span>
                {i === 0 && <img src="/brand/mascot-throw.webp" alt="" className="hidden lg:block absolute right-4 top-10 w-56 opacity-90 group-hover:scale-105 transition-transform" />}
                <span className="absolute inset-0 opacity-0 group-hover:opacity-100 transition-opacity" style={{ boxShadow: `inset 0 0 0 1px ${s.accent}, 0 0 30px ${s.accent}55` }} />
                <div className="flex items-start justify-between">
                  <span className="font-s7-mono text-xs tracking-widest" style={{ color: s.accent }}>{s.short}</span>
                  {i === 0 && <span className="font-s7-mono text-[10px] uppercase tracking-widest bg-s7-violet text-white px-2 py-0.5">Juego de la casa</span>}
                </div>
                <div>
                  <p className={`text-white font-bold leading-tight ${i === 0 ? 'text-3xl' : 'text-lg'}`}>{g.name}</p>
                  <p className="text-xs text-gray-400 mt-1">
                    {total ? `${g.singles} singles · ${g.products} productos` : 'Pregunta en tienda'}
                  </p>
                </div>
              </Link>
            )
          })}
          <Link to="/catalogo" className="s7-cut border border-dashed border-s7-line hover:border-s7-neon p-5 min-h-36 flex flex-col justify-end text-gray-400 hover:text-white transition-colors">
            <span className="font-s7-mono text-xs tracking-widest text-s7-cyan">ALL</span>
            <span className="text-lg font-bold">Todo el catálogo →</span>
          </Link>
        </div>
      </section>

      {/* E16: each game's newest set (same list as the TCG menu) */}
      {data.games.some(g => data.newest_sets?.[g.id]?.length) && (
        <section>
          <SectionHeading kicker="sets nuevos" title="LO MÁS NUEVO" action={{ to: '/carta', label: 'Todos los sets' }} />
          <div className="grid grid-cols-2 sm:grid-cols-3 lg:grid-cols-4 gap-3">
            {data.games.map(g => ({ g, set: data.newest_sets?.[g.id]?.find(x => x.slug) })).filter(x => x.set).map(({ g, set }) => {
              const st = gameStyle(g.id)
              return (
                <div key={set!.set_id} className="relative s7-cut bg-s7-panel border border-s7-line hover:border-s7-neon p-4 flex flex-col gap-2"
                     style={{ boxShadow: `inset 0 -60px 60px -50px ${st.accent}33` }}>
                  <div className="flex items-center justify-between">
                    <span className="font-s7-mono text-[10px] tracking-widest" style={{ color: st.accent }}>{g.name}</span>
                    {set!.badge && <span className={`text-[9px] font-bold uppercase px-1 ${set!.badge === 'preventa' ? 'bg-s7-pink text-white' : 'bg-s7-neon text-s7-ink'}`}>{set!.badge === 'preventa' ? 'Preventa' : 'Nuevo'}</span>}
                  </div>
                  <Link to={`/carta/${set!.slug}?in_stock=1`} className="flex items-center gap-2 text-white font-bold leading-tight hover:text-s7-neon">
                    {set!.icon && <img src={set!.icon} alt="" className="w-6 h-6 invert opacity-80 shrink-0" />}
                    <span>{set!.name}</span>
                  </Link>
                  <p className="text-xs text-gray-400">{new Date(set!.released_at + 'T12:00:00').toLocaleDateString('es-MX', { month: 'long', year: 'numeric' })}</p>
                  <div className="flex gap-3 text-[11px] font-s7-mono uppercase mt-auto">
                    <Link to={`/carta/${set!.slug}?in_stock=1`} className="text-gray-300 hover:text-white">Cartas</Link>
                    <Link to={`/sellado/${set!.slug}`} className="text-gray-300 hover:text-white">Sellado</Link>
                  </div>
                </div>
              )
            })}
          </div>
        </section>
      )}

      {/* Categories */}
      <section>
        <SectionHeading kicker="por tipo" title="QUE BUSCAS?" />
        <div className="grid grid-cols-2 lg:grid-cols-4 gap-3">
          {data.categories.map(c => (
            <Link key={c.id} to={c.id === 'board_game' ? '/juegos-de-mesa' : c.id === 'printed_3d' ? '/taller' : `/catalogo?type=${c.id}`}
                  className="s7-cut-sm bg-s7-panel/70 border border-s7-line hover:border-s7-violet hover:bg-s7-wall/30 p-5 flex items-center gap-4 transition-colors">
              <CategoryIcon id={c.id} className="w-9 h-9 shrink-0 text-s7-neon" />
              <span>
                <span className="block text-white font-semibold">{CATEGORY_LABEL[c.id] ?? c.name}</span>
                <span className="block text-xs text-gray-400">{CATEGORY_BLURB[c.id]}</span>
              </span>
            </Link>
          ))}
        </div>
      </section>

      {/* New arrivals */}
      <section>
        <SectionHeading kicker="recien llegado" title="NOVEDADES" action={{ to: '/catalogo?sort=new', label: 'Ver todo' }} />
        {data.new_arrivals.length > 0 ? (
          <div className="grid grid-cols-2 sm:grid-cols-3 md:grid-cols-4 lg:grid-cols-6 gap-3">
            {data.new_arrivals.map(item => <ProductCard key={item.id} item={item} onAdd={add} />)}
          </div>
        ) : (
          <EmptyRail loaded={loaded} />
        )}
      </section>

      {/* Tournaments */}
      <section id="torneos" className="scroll-mt-32 relative s7-cut bg-s7-panel border border-s7-line overflow-hidden">
        <div className="grid md:grid-cols-[1fr_auto] gap-6 p-6 sm:p-10">
          <div>
            <SectionHeading kicker="comunidad" title="PROXIMOS EVENTOS" />
            {data.events.length > 0 ? (
              <ul className="divide-y divide-s7-line">
                {data.events.map(e => (
                  <li key={e.id} className="py-3">
                   <Link to={`/eventos/${e.id}`} className="flex items-center gap-4 hover:bg-s7-night/60">
                    {e.starts_at && <DateTile iso={e.starts_at} />}
                    <span className="font-s7-mono text-xs w-12" style={{ color: gameStyle(e.game_id).accent }}>{gameStyle(e.game_id).short}</span>
                    <span className="flex-1">
                      <span className="block text-white">{e.name}</span>
                      <span className="block text-xs text-gray-400">
                        {[e.format, e.max_players ? `cupo ${e.max_players}` : null, e.entry_fee_cents ? `entrada ${money(e.entry_fee_cents / 100)}` : 'entrada libre'].filter(Boolean).join(' · ')}
                      </span>
                    </span>
                    {e.starts_at && <span className="font-s7-mono text-sm text-s7-cyan">{new Date(e.starts_at + 'Z').toLocaleTimeString('es-MX', { hour: '2-digit', minute: '2-digit' })}</span>}
                   </Link>
                  </li>
                ))}
              </ul>
            ) : (
              <p className="text-gray-400 max-w-md">Jugamos cada semana. Pregunta por el calendario en tienda o por WhatsApp; aquí verás los próximos torneos.</p>
            )}
            <Link to="/eventos" className="inline-block mt-4 text-s7-neon hover:text-white font-semibold">Ver toda la cartelera →</Link>
          </div>
          <img src="/brand/mascot-throw.webp" alt="" className="hidden md:block w-64 self-center" />
        </div>
      </section>

      {/* Everything the store does */}
      <section>
        <SectionHeading kicker="más que una tienda" title="LO QUE HAY EN EL SECTOR" />
        <div className="grid sm:grid-cols-2 lg:grid-cols-4 gap-3">
          {FEATURES.map(f => (
            <Link key={f.title} to={f.to} className="group s7-cut-sm bg-s7-panel/70 border border-s7-line hover:border-s7-violet hover:bg-s7-wall/30 p-5 flex gap-4 transition-colors">
              <CategoryIcon id={f.icon} className="w-8 h-8 shrink-0 text-s7-neon group-hover:text-s7-cyan transition-colors" />
              <span>
                <span className="block text-white font-semibold">{f.title}</span>
                <span className="block text-sm text-gray-400 mt-1">{f.text}</span>
              </span>
            </Link>
          ))}
        </div>
      </section>

      {/* Visit */}
      <section id="visitanos" className="scroll-mt-32 grid md:grid-cols-2 gap-6 items-center">
        <div>
          <SectionHeading kicker="ven a jugar" title="VISITANOS" />
          <div className="space-y-3 text-gray-300">
            {store.address ? <p>{store.address}</p> : <p className="text-gray-500">Agrega la dirección en Configuración → Tienda online.</p>}
            {store.hours && <p className="whitespace-pre-line font-s7-mono text-sm">{store.hours}</p>}
            <div className="flex flex-wrap gap-3 pt-2">
              {store.maps_url && <a href={store.maps_url} target="_blank" rel="noreferrer" className="s7-cut-sm bg-s7-violet text-white px-4 py-2 text-sm font-semibold hover:bg-s7-neon hover:text-s7-ink">Cómo llegar</a>}
              {store.whatsapp && <a href={`https://wa.me/${store.whatsapp}?text=${encodeURIComponent('Hola Sector Seven, tengo una pregunta')}`} target="_blank" rel="noreferrer" className="s7-cut-sm border border-s7-cyan text-s7-cyan px-4 py-2 text-sm font-semibold hover:bg-s7-cyan hover:text-s7-ink">WhatsApp</a>}
              {store.phone && <a href={`tel:${store.phone}`} className="s7-cut-sm border border-s7-line px-4 py-2 text-sm hover:border-s7-neon">Llamar {store.phone}</a>}
            </div>
          </div>
        </div>
        <div className="s7-cut bg-gradient-to-br from-s7-wall to-s7-ink border border-s7-line aspect-video flex items-center justify-center s7-crosshairs">
          <img src="/brand/wordmark-light.png" alt="" className="w-2/3 opacity-90" />
        </div>
      </section>
    </div>
  )
}

function EmptyRail({ loaded }: { loaded: boolean }) {
  return (
    <div className="s7-cut-sm border border-dashed border-s7-line p-10 text-center text-gray-400">
      {loaded ? 'Estamos acomodando el inventario. Vuelve pronto o pregúntanos por WhatsApp.' : 'Cargando…'}
    </div>
  )
}
