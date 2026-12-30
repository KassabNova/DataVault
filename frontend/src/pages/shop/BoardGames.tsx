// /juegos-de-mesa: the competitor's board game filters (Solo en stock, Idioma, Jugadores, Duración,
// Nivel, Edad, Precio, Tipo de juego, Oferta, Mecánica, Temática, Editorial) and "¿Cómo quieres jugar?"
// occasions, with live counts. Filters live in the URL so links and the back button keep them.
import { useEffect, useMemo, useState } from 'react'
import { Link, useSearchParams } from 'react-router-dom'
import { api } from '../../services/api'
import { money, toCartItem, type ShopItem } from '../../components/shop/data'
import { SectionHeading } from '../../components/shop/ui'
import { CategoryIcon } from '../../components/shop/icons'
import { Mascot } from '../../components/Mascot'
import { useToast } from '../../components/Toast'
import { useCart } from './ShopCart'

interface Info { language: string | null; min_players: number | null; max_players: number | null; min_minutes: number | null; max_minutes: number | null; level: string | null; min_age: number | null; game_type: string | null; publisher: string | null; compare_at_cents: number | null }
type Game = ShopItem & { info: Info }
type Options = Record<string, Record<string, string>>
interface Page { items: Game[]; total: number; facets: Record<string, Record<string, number>> }

const GROUPS: [string, string][] = [['idioma', 'Idioma'], ['jugadores', 'Jugadores'], ['duracion', 'Duración'], ['nivel', 'Nivel'], ['edad', 'Edad'],
  ['precio', 'Precio'], ['tipo', 'Tipo de juego'], ['oferta', 'Oferta'], ['mecanica', 'Mecánica'], ['tematica', 'Temática'], ['editorial', 'Editorial']]
const OCCASION_ICON: Record<string, string> = { 'en-espanol': '🇲🇽', 'para-dos': '👥', cooperativos: '🤝', 'para-fiestas': '🎉', familiares: '👨‍👩‍👧', 'para-adultos': '🍷', baratos: '💸', estrategicos: '🧠' }
const SORTS: Record<string, string> = { name: 'Nombre', new: 'Recién llegado', price_asc: 'Precio: menor a mayor', price_desc: 'Precio: mayor a menor' }
const LEVEL_DOTS: Record<string, number> = { ligero: 1, medio: 2, pesado: 3, exigente: 4 }
const PER_PAGE = 24
const panel = 's7-cut-sm bg-s7-panel/80 border border-s7-line'

export default function BoardGames() {
  const [params, setParams] = useSearchParams()
  const [opts, setOpts] = useState<Options | null>(null)
  const [data, setData] = useState<Page | null>(null)
  const [drawer, setDrawer] = useState(false)
  const [query, setQuery] = useState(params.get('q') ?? '')
  const { addItem } = useCart()
  const toast = useToast()
  const page = Number(params.get('page') ?? 1)

  useEffect(() => { api.get('/public/shop/board-games/options').then(r => setOpts(r.data)).catch(() => setOpts({})) }, [])
  const key = params.toString()
  useEffect(() => {
    const p: Record<string, string> = Object.fromEntries(new URLSearchParams(key))
    api.get<Page>('/public/shop/board-games', { params: { ...p, per_page: PER_PAGE } }).then(r => setData(r.data)).catch(() => setData({ items: [], total: 0, facets: {} }))
  }, [key])
  useEffect(() => { const t = setTimeout(() => { if (query !== (params.get('q') ?? '')) set('q', query || null) }, 300); return () => clearTimeout(t) })  

  const selected = (g: string) => (params.get(g) ?? '').split(',').filter(Boolean)
  function set(k: string, v: string | null) {
    const n = new URLSearchParams(params)
    if (v) n.set(k, v); else n.delete(k)
    if (k !== 'page') n.delete('page')
    setParams(n, { replace: k === 'q' })
  }
  const toggle = (g: string, v: string) => { const cur = selected(g); set(g, (cur.includes(v) ? cur.filter(x => x !== v) : [...cur, v]).join(',') || null) }
  const active = useMemo(() => GROUPS.flatMap(([g]) => selected(g).map(v => ({ g, v }))).concat(selected('ocasion').map(v => ({ g: 'ocasion', v }))), [key]) // eslint-disable-line react-hooks/exhaustive-deps
  const label = (g: string, v: string) => opts?.[g]?.[v] ?? v
  const clear = () => setParams(new URLSearchParams(params.get('sort') ? { sort: params.get('sort')! } : {}))
  const facets = data?.facets ?? {}
  const pages = Math.max(1, Math.ceil((data?.total ?? 0) / PER_PAGE))

  const filters = (
    <div className="space-y-1">
      <label className="flex items-center justify-between gap-3 py-2 cursor-pointer">
        <span className="text-white text-sm">Solo en stock</span>
        <span className={`relative w-10 h-5 rounded-full transition-colors ${params.get('stock') ? 'bg-s7-violet' : 'bg-s7-line'}`}>
          <span className={`absolute top-0.5 w-4 h-4 rounded-full bg-white transition-transform ${params.get('stock') ? 'translate-x-5' : 'translate-x-0.5'}`} />
          <input type="checkbox" className="sr-only" checked={!!params.get('stock')} onChange={e => set('stock', e.target.checked ? '1' : null)} />
        </span>
      </label>
      {GROUPS.map(([g, title]) => {
        const values = g === 'editorial' ? Object.fromEntries(Object.keys(facets.editorial ?? {}).sort().map(v => [v, v])) : opts?.[g] ?? {}
        return <FilterGroup key={g} title={title} count={selected(g).length} values={values} counts={facets[g] ?? {}} chosen={selected(g)} onToggle={v => toggle(g, v)}
          note={g === 'mecanica' || g === 'tematica' ? 'Con todas las que elijas' : undefined} />
      })}
    </div>
  )

  return (
    <div className="py-6">
      <SectionHeading kicker="para la mesa" title="JUEGOS DE MESA" />
      <p className="text-sm text-gray-400 -mt-2 mb-5">{data ? `${data.total.toLocaleString('es-MX')} juego${data.total === 1 ? '' : 's'}` : 'Cargando…'}</p>

      <p className="font-s7-mono text-xs tracking-[0.3em] uppercase text-s7-cyan mb-2">¿Cómo quieres jugar?</p>
      <div className="flex gap-2 overflow-x-auto pb-2 mb-6 -mx-4 px-4 sm:mx-0 sm:px-0 sm:flex-wrap">
        {Object.entries(opts?.ocasion ?? {}).map(([k, v]) => {
          const on = selected('ocasion').includes(k)
          return (
            <button key={k} onClick={() => toggle('ocasion', k)} aria-pressed={on}
              className={`shrink-0 s7-cut-sm flex items-center gap-2 px-4 py-2.5 border text-sm transition-all ${on ? 'bg-s7-violet border-s7-violet text-white -translate-y-0.5 shadow-lg shadow-s7-violet/30' : 'border-s7-line text-gray-200 hover:border-s7-neon hover:-translate-y-0.5'}`}>
              <span className="text-lg leading-none">{OCCASION_ICON[k]}</span>{v}
              <span className={`font-s7-mono text-[10px] ${on ? 'text-white/80' : 'text-gray-500'}`}>{facets.ocasion?.[k] ?? 0}</span>
            </button>
          )
        })}
      </div>

      <div className="grid lg:grid-cols-[16rem_1fr] gap-6 items-start">
        <aside className={`${panel} p-4 hidden lg:block sticky top-36`}>
          <p className="font-s7-mono text-xs tracking-[0.3em] uppercase text-gray-400 mb-1">Filtros</p>
          {filters}
        </aside>

        <div className="min-w-0">
          <div className="flex flex-wrap gap-2 mb-3">
            <input value={query} onChange={e => setQuery(e.target.value)} placeholder="Busca por nombre o editorial…"
              className="flex-1 min-w-48 bg-s7-night border border-s7-line focus:border-s7-violet outline-none px-3 py-2 text-sm text-white" />
            <select value={params.get('sort') ?? 'name'} onChange={e => set('sort', e.target.value === 'name' ? null : e.target.value)} className="bg-s7-night border border-s7-line px-3 py-2 text-sm text-white">
              {Object.entries(SORTS).map(([k, v]) => <option key={k} value={k}>{v}</option>)}
            </select>
            <button onClick={() => setDrawer(true)} className="lg:hidden s7-cut-sm border border-s7-neon text-s7-neon px-4 py-2 text-sm">
              Filtros{active.length + (params.get('stock') ? 1 : 0) ? ` (${active.length + (params.get('stock') ? 1 : 0)})` : ''}
            </button>
          </div>
          {(active.length > 0 || params.get('stock')) && (
            <div className="flex flex-wrap items-center gap-2 mb-4">
              {params.get('stock') && <ActiveChip text="Solo en stock" onRemove={() => set('stock', null)} />}
              {active.map(a => <ActiveChip key={a.g + a.v} text={label(a.g, a.v)} onRemove={() => toggle(a.g, a.v)} />)}
              <button onClick={clear} className="text-xs text-gray-400 hover:text-white underline">Limpiar todo</button>
            </div>
          )}

          {data === null ? <p className="text-gray-400">Cargando…</p> : data.items.length === 0 ? (
            <div className={`${panel} p-8 flex items-center gap-6`}>
              <Mascot pose="tableflip" className="w-24" />
              <div><p className="text-white">Ningún juego con estos filtros.</p><button onClick={clear} className="text-s7-neon text-sm mt-1">Quitar filtros →</button></div>
            </div>
          ) : (
            <div className="grid grid-cols-2 md:grid-cols-3 xl:grid-cols-4 gap-4">
              {data.items.map((g, i) => <GameCard key={g.id} g={g} delay={i} onAdd={() => { addItem(toCartItem(g)); toast('Agregado al carrito') }} />)}
            </div>
          )}
          {pages > 1 && (
            <div className="flex items-center justify-center gap-3 mt-8 text-sm">
              <button disabled={page <= 1} onClick={() => set('page', String(page - 1))} className="px-3 py-1.5 border border-s7-line disabled:opacity-30">←</button>
              <span className="font-s7-mono text-gray-400">{page} / {pages}</span>
              <button disabled={page >= pages} onClick={() => set('page', String(page + 1))} className="px-3 py-1.5 border border-s7-line disabled:opacity-30">→</button>
            </div>
          )}
        </div>
      </div>

      {/* Phone: filters slide in from the side. */}
      <div className={`fixed inset-0 z-50 lg:hidden transition ${drawer ? 'visible' : 'invisible'}`} aria-hidden={!drawer}>
        <div onClick={() => setDrawer(false)} className={`absolute inset-0 bg-black/60 transition-opacity duration-300 ${drawer ? 'opacity-100' : 'opacity-0'}`} />
        <div className={`absolute right-0 top-0 h-full w-[85%] max-w-sm bg-s7-ink border-l border-s7-line flex flex-col transition-transform duration-300 ${drawer ? 'translate-x-0' : 'translate-x-full'}`}>
          <div className="flex items-center justify-between p-4 border-b border-s7-line"><p className="text-white font-semibold">Filtros</p><button onClick={() => setDrawer(false)} aria-label="Cerrar" className="text-xl">✕</button></div>
          <div className="flex-1 overflow-y-auto px-4">{filters}</div>
          <div className="p-4 border-t border-s7-line flex gap-3">
            <button onClick={clear} className="flex-1 border border-s7-line py-2.5 text-sm">Limpiar</button>
            <button onClick={() => setDrawer(false)} className="flex-1 s7-cut-sm bg-s7-violet text-white font-semibold py-2.5 text-sm">Ver {data?.total ?? 0}</button>
          </div>
        </div>
      </div>
    </div>
  )
}

function FilterGroup({ title, count, values, counts, chosen, onToggle, note }: {
  title: string; count: number; values: Record<string, string>; counts: Record<string, number>; chosen: string[]; onToggle: (v: string) => void; note?: string
}) {
  const [open, setOpen] = useState(count > 0)
  const [all, setAll] = useState(false)
  const entries = Object.entries(values)
  const list = all ? entries : entries.slice(0, 8)
  return (
    <div className="border-t border-s7-line">
      <button onClick={() => setOpen(o => !o)} aria-expanded={open} className="w-full flex items-center justify-between py-2.5 text-xs font-s7-mono tracking-widest uppercase text-gray-300 hover:text-white">
        <span>{title}{count > 0 && <span className="ml-2 px-1.5 bg-s7-violet text-white rounded">{count}</span>}</span>
        <span className={`transition-transform duration-300 ${open ? 'rotate-180 text-s7-neon' : ''}`}>▾</span>
      </button>
      <div className={`grid transition-[grid-template-rows] duration-300 ${open ? 'grid-rows-[1fr]' : 'grid-rows-[0fr]'}`}>
        <div className="overflow-hidden">
          {note && <p className="text-[11px] text-gray-500 mb-1">{note}</p>}
          {entries.length === 0 ? <p className="text-xs text-gray-500 pb-3">Sin opciones</p> : (
            <ul className="pb-3 space-y-0.5">
              {list.map(([v, l]) => {
                const n = counts[v] ?? 0, on = chosen.includes(v)
                return (
                  <li key={v}>
                    <label className={`flex items-center gap-2 py-1 text-sm cursor-pointer ${!n && !on ? 'opacity-40' : ''}`}>
                      <span className={`w-4 h-4 border flex items-center justify-center text-[10px] transition-colors ${on ? 'bg-s7-violet border-s7-violet text-white' : 'border-s7-line'}`}>{on ? '✓' : ''}</span>
                      <input type="checkbox" className="sr-only" checked={on} onChange={() => onToggle(v)} disabled={!n && !on} />
                      <span className="flex-1 text-gray-200">{l}</span><span className="font-s7-mono text-[10px] text-gray-500">{n}</span>
                    </label>
                  </li>
                )
              })}
              {entries.length > 8 && <li><button onClick={() => setAll(a => !a)} className="text-xs text-s7-neon mt-1">{all ? 'Ver menos' : `Ver ${entries.length - 8} más`}</button></li>}
            </ul>
          )}
        </div>
      </div>
    </div>
  )
}

function ActiveChip({ text, onRemove }: { text: string; onRemove: () => void }) {
  return <button onClick={onRemove} className="s7-folder-item flex items-center gap-1.5 text-xs px-2.5 py-1 bg-s7-violet/20 border border-s7-violet text-white hover:bg-s7-violet/40">{text}<span aria-hidden>✕</span></button>
}

function GameCard({ g, delay, onAdd }: { g: Game; delay: number; onAdd: () => void }) {
  const i = g.info
  const players = i.min_players ? (i.max_players && i.max_players !== i.min_players ? `${i.min_players}–${i.max_players}` : `${i.min_players}`) : null
  const minutes = i.min_minutes ? (i.max_minutes && i.max_minutes !== i.min_minutes ? `${i.min_minutes}–${i.max_minutes}'` : `${i.min_minutes}'`) : null
  const sale = i.compare_at_cents && i.compare_at_cents > (g.price_cents ?? 0)
  return (
    <article style={{ animationDelay: `${Math.min(delay, 12) * 30}ms` }} className={`s7-folder-item group relative flex flex-col ${panel} hover:border-s7-violet transition-colors`}>
      <div className="relative aspect-square bg-s7-night overflow-hidden">
        {g.image_url ? <img src={g.image_url} alt={g.name} loading="lazy" className="w-full h-full object-contain p-3 group-hover:scale-[1.04] transition-transform duration-300" />
          : <div className="w-full h-full flex items-center justify-center"><CategoryIcon id="board_game" className="w-14 h-14 text-s7-neon" /></div>}
        <div className="absolute top-2 left-2 flex gap-1">
          {sale && <span className="font-s7-mono text-[9px] px-1.5 py-0.5 bg-s7-lime text-s7-ink font-bold">OFERTA</span>}
          {i.language && <span className="font-s7-mono text-[9px] px-1.5 py-0.5 bg-s7-ink/80 border border-s7-line text-gray-200">{{ es: 'ES', en: 'EN', es_en: 'ES/EN', multi: 'MULTI' }[i.language]}</span>}
        </div>
      </div>
      <div className="flex flex-col flex-1 p-3 gap-1">
        <Link to={`/producto/${g.id}`} className="text-sm text-white leading-snug line-clamp-2 after:absolute after:inset-0 hover:text-s7-neon">{g.name}</Link>
        <p className="font-s7-mono text-[10px] uppercase tracking-wider text-gray-400 flex flex-wrap gap-x-2">
          {players && <span>👥 {players}</span>}{minutes && <span>⏱ {minutes}</span>}{i.min_age != null && <span>{i.min_age}+</span>}
        </p>
        {i.level && <p className="flex items-center gap-1 text-[10px] text-gray-400"><span className="flex gap-0.5">{[1, 2, 3, 4].map(n => <span key={n} className={`w-1.5 h-1.5 rotate-45 ${n <= LEVEL_DOTS[i.level!] ? 'bg-s7-neon' : 'bg-s7-line'}`} />)}</span>{i.level[0].toUpperCase() + i.level.slice(1)}</p>}
        <div className="mt-auto pt-2 flex items-end justify-between gap-2">
          <div>
            {sale && <span className="block text-xs text-gray-500 line-through">{money(i.compare_at_cents! / 100)}</span>}
            <span className="text-lg font-bold text-white">{money(g.price)}</span>
            <span className={`block text-[11px] ${g.available > 0 ? 'text-gray-400' : 'text-s7-pink'}`}>{g.available > 0 ? (g.available === 1 ? 'Última pieza' : `Quedan ${g.available}`) : 'Agotado'}</span>
          </div>
          <button disabled={g.available < 1} onClick={onAdd} aria-label={`Agregar ${g.name}`} className="relative z-10 s7-cut-sm bg-s7-violet hover:bg-s7-neon hover:text-s7-ink text-white text-xs font-semibold px-3 py-2 disabled:opacity-30">Agregar</button>
        </div>
      </div>
    </article>
  )
}
