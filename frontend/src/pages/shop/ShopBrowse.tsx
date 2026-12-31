import { useEffect, useMemo, useState } from 'react'
import { Link, useSearchParams } from 'react-router-dom'
import { api } from '../../services/api'
import { CATEGORY_LABEL, FOLDER_TITLE, folderCategories, gameStyle, toCartItem, useShopData, type ShopItem } from '../../components/shop/data'
import { ProductCard } from '../../components/shop/ui'
import { useToast } from '../../components/Toast'
import { useCart } from './ShopCart'

const TYPES = ['all', 'single', 'sealed', 'board_game', 'accessory', 'hobby', 'printed_3d'] as const
const SORTS: Record<string, string> = { name: 'Nombre', popular: 'Populares', new: 'Recién llegado', price_asc: 'Precio: menor a mayor', price_desc: 'Precio: mayor a menor' }
const PER_PAGE = 24
/** "alternate_art" → "Alternate Art" (tags are the treatment labels, normalised). */
const tagLabel = (t: string) => t.split('_').map(w => w.charAt(0).toUpperCase() + w.slice(1)).join(' ')

interface Page { items: ShopItem[]; total: number; unknown?: string[]; treatments?: { tag: string; count: number }[]; popular_note?: { text: string } }

/** Catalog: everything filterable from the URL (?game=&type=&q=&sort=), so links from the home page and header land pre-filtered. */
export default function ShopBrowse() {
  const [params, setParams] = useSearchParams()
  const game = params.get('game') ?? ''
  const type = (params.get('type') ?? 'all') as (typeof TYPES)[number]
  const q = params.get('q') ?? ''
  const sort = params.get('sort') ?? 'name'
  const treatment = params.get('treatment') ?? ''
  // ?folder=tcg|hobby (header tabs): only that folder's categories
  const folder = params.get('folder') ?? ''
  const folderCats = useMemo(() => (folder ? folderCategories(folder) : []), [folder])
  const { data } = useShopData()
  const { addItem } = useCart()
  const toast = useToast()
  const [query, setQuery] = useState(q)
  // Paging and results belong to one set of filters; changing a filter starts over at page 1.
  const filters = [game, type, q, sort, folder, treatment].join('|')
  const [paging, setPaging] = useState({ filters, page: 1 })
  const page = paging.filters === filters ? paging.page : 1
  const [result, setResult] = useState<{ key: string; items: ShopItem[]; total: number; treatments: { tag: string; count: number }[]; unknown: string[] }>({ key: '', items: [], total: 0, treatments: [], unknown: [] })
  const loading = result.key !== `${filters}#${page}`
  const { items, total, treatments, unknown } = result

  const set = (key: string, value: string) => {
    const next = new URLSearchParams(params)
    if (value && !(key === 'type' && value === 'all') && !(key === 'sort' && value === 'name')) next.set(key, value)
    else next.delete(key)
    setParams(next)
  }

  // Search box writes to the URL after a short pause.
  useEffect(() => {
    const t = setTimeout(() => { if (query !== q) set('q', query) }, 350)
    return () => clearTimeout(t)
  }, [query]) // eslint-disable-line react-hooks/exhaustive-deps

  useEffect(() => {
    let cancelled = false
    const key = `${filters}#${page}`
    const base: Record<string, string | number> = { per_page: PER_PAGE, page, sort }
    if (q) base.q = q
    if (game) base.game = game
    const calls: Promise<Page>[] = []
    const productCats = type !== 'all' ? [type] : folderCats.filter(c => c !== 'single')
    if (type === 'single' || (type === 'all' && (!folder || folderCats.includes('single')))) calls.push(api.get('/public/shop/cards', { params: treatment ? { ...base, treatment } : base }).then(r => r.data))
    if (type !== 'single' && !treatment && (!folder || productCats.length)) calls.push(api.get('/public/shop/products', { params: productCats.length ? { ...base, category: productCats.join(',') } : base }).then(r => r.data))
    Promise.all(calls).then(pages => {
      if (cancelled) return
      const merged = pages.flatMap(p => p.items)
      const pageTotal = pages.reduce((n, p) => n + p.total, 0)
      const facets = pages.find(p => p.treatments)?.treatments ?? []
      setResult(prev => ({ key, total: pageTotal, unknown: pages.find(p => p.unknown)?.unknown ?? [], treatments: page === 1 ? facets : prev.treatments, items: page === 1 ? merged : [...prev.items, ...merged] }))
    }).catch(() => { if (!cancelled) setResult({ key, items: [], total: 0, treatments: [], unknown: [] }) })
    return () => { cancelled = true }
  }, [filters, game, type, q, sort, page, folder, folderCats, treatment])

  const add = (item: ShopItem) => { addItem(toCartItem(item)); toast(`${item.base_name ?? item.name}${item.kind === 'card' && item.condition ? ` (${item.condition})` : ''} → carrito`) }
  const current = data.games.find(g => g.id === game)
  const accent = gameStyle(game || null).accent

  return (
    <div>
      <div className="mb-6">
        <p className="font-s7-mono text-xs tracking-[0.3em] uppercase mb-2" style={{ color: game ? accent : '#22e6ff' }}>
          // {current ? gameStyle(game).short : 'catálogo'}
        </p>
        <h1 className="text-3xl font-bold text-white">
          {current?.name ?? (folder ? FOLDER_TITLE[folder] ?? 'Catálogo' : 'Todo el catálogo')}{type !== 'all' && <span className="text-gray-400"> · {CATEGORY_LABEL[type]}</span>}
        </h1>
        <p className="text-sm text-gray-400 mt-1">{loading && page === 1 ? 'Buscando…' : `${total} resultados`}
          {game && (type === 'single' || type === 'all') && <> · <Link to={`/carta/${game}`} className="text-s7-neon hover:text-white">Explorar por set →</Link></>}</p>
      </div>

      <div className="grid grid-cols-1 lg:grid-cols-[220px_1fr] gap-6">
        {/* Filters */}
        <aside className="space-y-6 min-w-0">
          <div>
            <input value={query} onChange={e => setQuery(e.target.value)} placeholder="Buscar… (ej. c:r t:instant)"
                   className="w-full bg-s7-night border border-s7-line focus:border-s7-violet outline-none px-3 py-2 text-sm text-white s7-cut-sm" />
            <Link to="/ayuda/busqueda" className="block mt-1 text-[11px] text-gray-500 hover:text-s7-neon">¿Cómo buscar? · How to search</Link>
            {unknown.length > 0 && <p className="mt-1 text-[11px] text-s7-pink">No entendimos: {unknown.join(', ')}</p>}
          </div>
          <FilterGroup title="Tipo">
            {TYPES.filter(t => t === 'all' || !folder || folderCats.includes(t)).map(t => (
              <Chip key={t} active={type === t} onClick={() => set('type', t)}>{t === 'all' ? 'Todo' : CATEGORY_LABEL[t]}</Chip>
            ))}
          </FilterGroup>
          <FilterGroup title="Juego">
            <Chip active={!game} onClick={() => set('game', '')}>Todos</Chip>
            {data.games.map(g => (
              <Chip key={g.id} active={game === g.id} onClick={() => set('game', g.id)} accent={gameStyle(g.id).accent}>{g.name}</Chip>
            ))}
          </FilterGroup>
          {(treatments.length > 0 || treatment) && (
            <FilterGroup title="Tratamiento">
              <Chip active={!treatment} onClick={() => set('treatment', '')}>Todos</Chip>
              {treatment && !treatments.some(t => t.tag === treatment) && <Chip active onClick={() => set('treatment', '')}>{tagLabel(treatment)}</Chip>}
              {treatments.map(t => (
                <Chip key={t.tag} active={treatment === t.tag} onClick={() => set('treatment', t.tag)}>{tagLabel(t.tag)} <span className="text-gray-500">({t.count})</span></Chip>
              ))}
            </FilterGroup>
          )}
          <FilterGroup title="Ordenar">
            <select value={sort} onChange={e => set('sort', e.target.value)}
                    className="w-full bg-s7-night border border-s7-line px-3 py-2 text-sm text-white">
              {Object.entries(SORTS).map(([k, v]) => <option key={k} value={k}>{v}</option>)}
            </select>
            {sort === 'popular' && <p className="text-[11px] text-gray-500">Lo más buscado y vendido primero.</p>}
          </FilterGroup>
        </aside>

        <section className="min-w-0">
          {items.length > 0 ? (
            <div className="grid grid-cols-2 sm:grid-cols-3 xl:grid-cols-4 gap-3">
              {items.map(item => <ProductCard key={`${item.kind}-${item.id}`} item={item} onAdd={add} />)}
            </div>
          ) : !loading && (
            <div className="s7-cut border border-dashed border-s7-line p-12 text-center">
              <img src="/brand/mascot-throw.webp" alt="" className="w-40 mx-auto mb-4 opacity-80" />
              <p className="text-white font-semibold">No encontramos nada con esos filtros.</p>
              <p className="text-sm text-gray-400 mt-1">Prueba otra búsqueda, o pregúntanos: si no está en línea, puede estar en tienda.</p>
            </div>
          )}
          {items.length < total && (
            <div className="text-center mt-8">
              <button onClick={() => setPaging({ filters, page: page + 1 })} disabled={loading}
                      className="s7-cut-sm border border-s7-neon text-s7-neon hover:bg-s7-neon hover:text-s7-ink px-6 py-2 text-sm font-semibold disabled:opacity-50">
                {loading ? 'Cargando…' : 'Cargar más'}
              </button>
            </div>
          )}
        </section>
      </div>
    </div>
  )
}

function FilterGroup({ title, children }: { title: string; children: React.ReactNode }) {
  return (
    <div>
      <p className="font-s7-mono text-[10px] uppercase tracking-[0.25em] text-gray-500 mb-2">{title}</p>
      <div className="flex lg:flex-col gap-1.5 overflow-x-auto pb-1 -mx-4 px-4 lg:mx-0 lg:px-0">{children}</div>
    </div>
  )
}

function Chip({ active, onClick, accent, children }: { active: boolean; onClick: () => void; accent?: string; children: React.ReactNode }) {
  return (
    <button onClick={onClick}
            className={`shrink-0 whitespace-nowrap text-left text-sm px-3 py-1.5 border transition-colors ${active ? 'bg-s7-violet border-s7-violet text-white' : 'border-s7-line text-gray-300 hover:border-s7-neon hover:text-white'}`}
            style={!active && accent ? { borderLeftColor: accent, borderLeftWidth: 3 } : undefined}>
      {children}
    </button>
  )
}
