// E13 task 3: /carta (games), /carta/<game> (sets), /carta/<game>/<set> (cards with filters). The URL is the state.
import { useEffect, useState } from 'react'
import { Link, useSearchParams } from 'react-router-dom'
import { api } from '../../services/api'
import { finishName } from '../../services/finish'
import { gameStyle, toCartItem, type ShopItem } from '../../components/shop/data'
import { ProductCard } from '../../components/shop/ui'
import { SetSymbol } from '../../components/shop/SetSymbol'
import { useToast } from '../../components/Toast'
import { useCart } from './ShopCart'

interface Facet { value: string | number; count: number }
interface Attr { es: string; en: string; values?: Record<string, string> }
interface Attrs { color: Attr; cost: (Attr & { source: string }) | null; type: Attr }
interface SetRow { slug: string; code: string; name: string; released_at: string | null; icon_url: string | null; variants: number }
interface CardsPage {
  game: { id: string; name: string }; set: { slug: string; code: string; name: string; icon_url: string | null; released_at: string | null }
  in_stock: boolean; total: number; page: number; per_page: number; items: ShopItem[]; unknown: string[]; attributes: Attrs
  facets: Record<'color' | 'type' | 'cost' | 'rarity' | 'treatment' | 'finish' | 'condition', Facet[]>
}

const SORTS: Record<string, string> = { number: 'Número', name: 'Nombre', price_asc: 'Precio: menor a mayor', price_desc: 'Precio: mayor a menor', popular: 'Populares', new: 'Recién llegado' }
const tag = (t: string) => t.split('_').map(w => w.charAt(0).toUpperCase() + w.slice(1)).join(' ')

export default function BrowseCards({ parts }: { parts: string[] }) {
  if (parts.length === 0) return <Games />
  if (parts.length === 1) return <GameSets game={parts[0]} />
  return <SetCards game={parts[0]} set={parts[1]} />
}

function NotFound({ what, suggestions }: { what: string; suggestions: { to: string; label: string }[] }) {
  return (
    <div className="py-12 text-center">
      <img src="/brand/mascot-throw.webp" alt="" className="w-40 mx-auto mb-4 opacity-80" />
      <p className="text-white font-semibold">No encontramos {what}.</p>
      {suggestions.length > 0 && <p className="text-sm text-gray-400 mt-2">¿Quisiste decir {suggestions.map((s, i) => <span key={s.to}>{i ? ', ' : ''}<Link to={s.to} className="text-s7-neon">{s.label}</Link></span>)}?</p>}
      <Link to="/carta" className="inline-block mt-4 text-s7-neon text-sm">Ver todos los juegos →</Link>
    </div>
  )
}

function Games() {
  const [rows, setRows] = useState<{ game_id: string; name: string; variants: number }[] | null>(null)
  useEffect(() => { api.get('/public/shop/browse/games').then(r => setRows(r.data)).catch(() => setRows([])) }, [])
  return (
    <div className="py-6">
      <p className="font-s7-mono text-xs tracking-[0.3em] uppercase text-s7-cyan mb-2">// singles</p>
      <h1 className="text-3xl font-bold text-white mb-6">Explora por juego</h1>
      {!rows ? <p className="text-gray-400">Cargando…</p> : (
        <div className="grid grid-cols-2 sm:grid-cols-3 lg:grid-cols-4 gap-3">{rows.map(g => {
          const s = gameStyle(g.game_id)
          return (
            <Link key={g.game_id} to={`/carta/${g.game_id}`} className="s7-cut bg-s7-panel border border-s7-line hover:border-s7-neon p-5 min-h-28 flex flex-col justify-between">
              <span className="font-s7-mono text-xs tracking-widest" style={{ color: s.accent }}>{s.short}</span>
              <span><span className="block text-white font-bold">{g.name}</span><span className="text-xs text-gray-400">{g.variants} en existencia</span></span>
            </Link>)
        })}</div>
      )}
    </div>
  )
}

function GameSets({ game }: { game: string }) {
  const [d, setD] = useState<{ key: string; data: { game: { name: string }; sets: SetRow[]; popular: ShopItem[] } | null; nf?: string[] } | null>(null)
  const { addItem } = useCart()
  const toast = useToast()
  useEffect(() => {
    let off = false
    api.get('/public/shop/browse/sets', { params: { game } }).then(r => { if (!off) setD({ key: game, data: r.data }) })
      .catch(e => { if (!off) setD({ key: game, data: null, nf: e?.response?.data?.detail?.suggestions ?? [] }) })
    return () => { off = true }
  }, [game])
  if (!d || d.key !== game) return <p className="py-16 text-gray-400 text-center">Cargando…</p>
  if (!d.data) return <NotFound what="ese juego" suggestions={(d.nf ?? []).map(g => ({ to: `/carta/${g}`, label: g }))} />
  const s = gameStyle(game)
  const add = (i: ShopItem) => { addItem(toCartItem(i)); toast(`${i.base_name ?? i.name} → carrito`) }
  return (
    <div className="py-6">
      <nav className="font-s7-mono text-xs uppercase tracking-widest text-gray-500 mb-4 flex gap-2"><Link to="/carta" className="hover:text-white">Singles</Link><span>/</span><span style={{ color: s.accent }}>{s.short}</span></nav>
      <h1 className="text-3xl font-bold text-white mb-6">{d.data.game.name}</h1>
      {d.data.popular.length > 0 && (<>
        <h2 className="font-s7-mono text-xs uppercase tracking-[0.3em] text-s7-cyan mb-3">// populares</h2>
        <div className="grid grid-cols-2 sm:grid-cols-4 gap-3 mb-8">{d.data.popular.slice(0, 4).map(i => <ProductCard key={`${i.card_id}-${i.finish}`} item={i} onAdd={add} />)}</div>
      </>)}
      <h2 className="font-s7-mono text-xs uppercase tracking-[0.3em] text-s7-cyan mb-3">// sets con existencia</h2>
      {d.data.sets.length === 0 ? <p className="text-gray-400">Todavía no tenemos singles de este juego en línea.</p> : (
        <ul className="grid sm:grid-cols-2 lg:grid-cols-3 gap-2">{d.data.sets.map(x => (
          <li key={x.slug}><Link to={`/carta/${x.slug}?in_stock=1`} className="flex items-center gap-3 s7-cut-sm border border-s7-line bg-s7-panel/60 hover:border-s7-neon px-3 py-2">
            <span className="text-xl w-6 text-center"><SetSymbol set={{ id: x.slug, name: x.name, code: x.code, icon_url: x.icon_url }} /></span>
            <span className="flex-1 min-w-0"><span className="block text-white truncate">{x.name}</span><span className="text-xs text-gray-500">{(x.released_at ?? '').slice(0, 4)} · {x.code.toUpperCase()}</span></span>
            <span className="text-xs text-gray-400">{x.variants}</span>
          </Link></li>))}</ul>
      )}
    </div>
  )
}

function SetCards({ game, set }: { game: string; set: string }) {
  const [params, setParams] = useSearchParams()
  const key = `${game}/${set}?${params.toString()}`
  const [st, setSt] = useState<{ key: string; data: CardsPage | null; nf?: { slug: string; name: string }[] } | null>(null)
  const [q, setQ] = useState(params.get('q') ?? '')
  const { addItem } = useCart()
  const toast = useToast()
  useEffect(() => {
    let off = false
    api.get('/public/shop/browse/cards', { params: { game, set, ...Object.fromEntries(params) } })
      .then(r => { if (!off) setSt({ key, data: r.data }) })
      .catch(e => { if (!off) setSt({ key, data: null, nf: e?.response?.data?.detail?.suggestions ?? [] }) })
    return () => { off = true }
  }, [key, game, set, params])
  useEffect(() => {
    const t = setTimeout(() => { if (q !== (params.get('q') ?? '')) put('q', q) }, 400)
    return () => clearTimeout(t)
  }, [q]) // eslint-disable-line react-hooks/exhaustive-deps

  function put(k: string, v: string | null) {
    const n = new URLSearchParams(params)
    if (v) n.set(k, v); else n.delete(k)
    if (k !== 'page') n.delete('page')
    setParams(n)
  }
  const toggleList = (k: string, v: string) => {
    const cur = (params.get(k) ?? '').split(',').filter(Boolean)
    put(k, (cur.includes(v) ? cur.filter(x => x !== v) : [...cur, v]).join(',') || null)
  }
  if (!st) return <p className="py-16 text-gray-400 text-center">Cargando…</p>
  if (!st.data && st.key === key) return <NotFound what="ese set" suggestions={(st.nf ?? []).map(s => ({ to: `/carta/${s.slug}?in_stock=1`, label: s.name }))} />
  if (!st.data) return <p className="py-16 text-gray-400 text-center">Cargando…</p>
  const d = st.data
  const A = d.attributes
  const g = gameStyle(game)
  const add = (i: ShopItem) => { addItem(toCartItem(i)); toast(`${i.base_name ?? i.name} → carrito`) }
  const active = ['color', 'cost', 'type', 'rarity', 'treatment', 'finish', 'condition', 'price', 'q'].filter(k => params.get(k))
  const colorName = (v: string) => A.color.values?.[v] ?? v
  const pages = Math.max(1, Math.ceil(d.total / d.per_page))
  const chip = (on: boolean) => `text-xs px-2 py-1 border ${on ? 'border-s7-neon bg-s7-violet/30 text-white' : 'border-s7-line text-gray-300 hover:border-s7-neon'}`
  const group = (title: string, k: string, list: Facet[], label: (v: string) => string = v => v, multi = true) => list.length > 0 && (
    <div><p className="font-s7-mono text-[10px] uppercase tracking-[0.25em] text-gray-500 mb-1.5">{title}</p>
      <div className="flex flex-wrap gap-1">{list.map(f => {
        const v = String(f.value)
        const on = multi ? (params.get(k) ?? '').split(',').includes(v) : params.get(k) === v
        return <button key={v} onClick={() => (multi ? toggleList(k, v) : put(k, on ? null : v))} className={chip(on)}>{label(v)} <span className="text-gray-500">{f.count}</span></button>
      })}</div></div>
  )
  return (
    <div className="py-6">
      <nav className="font-s7-mono text-xs uppercase tracking-widest text-gray-500 mb-4 flex gap-2 flex-wrap">
        <Link to="/carta" className="hover:text-white">Singles</Link><span>/</span>
        <Link to={`/carta/${game}`} className="hover:text-white" style={{ color: g.accent }}>{g.short}</Link><span>/</span><span>{d.set.name}</span>
      </nav>
      <div className="flex flex-wrap items-end gap-3 mb-5">
        <h1 className="text-3xl font-bold text-white mr-auto"><SetSymbol set={{ id: d.set.slug, name: d.set.name, code: d.set.code, icon_url: d.set.icon_url }} /> {d.set.name}
          <span className="block text-sm font-normal text-gray-400 mt-1">{d.game.name} · {d.total} {d.in_stock ? 'en existencia' : 'cartas en el set'}</span></h1>
        <label className="flex items-center gap-2 text-sm text-gray-300"><input type="checkbox" checked={params.get('in_stock') === '1'} onChange={e => put('in_stock', e.target.checked ? '1' : null)} />Solo en existencia</label>
        <select value={params.get('sort') ?? 'number'} onChange={e => put('sort', e.target.value === 'number' ? null : e.target.value)} className="bg-s7-night border border-s7-line px-3 py-1.5 text-sm text-white">
          {Object.entries(SORTS).map(([k, v]) => <option key={k} value={k}>{v}</option>)}
        </select>
      </div>
      <div className="grid lg:grid-cols-[240px_1fr] gap-6">
        <aside className="space-y-4 min-w-0">
          <div>
            <input value={q} onChange={e => setQ(e.target.value)} placeholder="Buscar… (ej. t:unit)" className="w-full bg-s7-night border border-s7-line px-3 py-2 text-sm text-white" />
            <Link to="/ayuda/busqueda" className="block mt-1 text-[11px] text-gray-500 hover:text-s7-neon">¿Cómo buscar? · How to search</Link>
            {d.unknown.length > 0 && <p className="mt-1 text-[11px] text-s7-pink">No entendimos: {d.unknown.join(', ')}</p>}
          </div>
          {group(A.color.es, 'color', d.facets.color, colorName)}
          {params.get('color')?.includes(',') && <label className="flex items-center gap-2 text-xs text-gray-400"><input type="checkbox" checked={params.get('color_mode') === 'exact'} onChange={e => put('color_mode', e.target.checked ? 'exact' : null)} />Exactamente esos colores</label>}
          {A.cost && group(A.cost.es, 'cost', d.facets.cost, v => v, false)}
          {group(A.type.es, 'type', d.facets.type)}
          {group('Rareza', 'rarity', d.facets.rarity)}
          {group('Tratamiento', 'treatment', d.facets.treatment, tag, false)}
          {group('Acabado', 'finish', d.facets.finish, finishName, false)}
          {group('Condición', 'condition', d.facets.condition, v => v, false)}
          <div><p className="font-s7-mono text-[10px] uppercase tracking-[0.25em] text-gray-500 mb-1.5">Precio (MXN)</p>
            <div className="flex flex-wrap gap-1">{['-50', '50-200', '200-1000', '1000-'].map(r => (
              <button key={r} onClick={() => put('price', params.get('price') === r ? null : r)} className={chip(params.get('price') === r)}>{r.startsWith('-') ? `hasta $${r.slice(1)}` : r.endsWith('-') ? `$${r.slice(0, -1)} o más` : `$${r.replace('-', '–$')}`}</button>
            ))}</div></div>
        </aside>
        <section className="min-w-0">
          {active.length > 0 && (
            <div className="flex flex-wrap gap-2 mb-3">{active.map(k => (
              <button key={k} onClick={() => { put(k, null); if (k === 'q') setQ('') }} className="text-xs px-2 py-1 bg-s7-violet/30 border border-s7-neon text-white">{k}: {params.get(k)} ✕</button>
            ))}<button onClick={() => { setQ(''); setParams(d.in_stock ? { in_stock: '1' } : {}) }} className="text-xs text-gray-400 hover:text-white">Quitar filtros</button></div>
          )}
          {d.items.length === 0 ? <p className="text-gray-400 border border-dashed border-s7-line p-10 text-center">Nada con esos filtros.{d.in_stock && ' Quita «Solo en existencia» para ver todo el set.'}</p> : (
            <div className="grid grid-cols-2 sm:grid-cols-3 xl:grid-cols-4 gap-3">{d.items.map((i, k) => <ProductCard key={`${i.card_id}-${i.finish}-${k}`} item={i} onAdd={add} />)}</div>
          )}
          {pages > 1 && (
            <div className="flex items-center justify-center gap-3 mt-6 text-sm">
              <button disabled={d.page <= 1} onClick={() => put('page', String(d.page - 1))} className="border border-s7-line px-3 py-1.5 disabled:opacity-40">← Anterior</button>
              <span className="text-gray-400">Página {d.page} de {pages}</span>
              <button disabled={d.page >= pages} onClick={() => put('page', String(d.page + 1))} className="border border-s7-line px-3 py-1.5 disabled:opacity-40">Siguiente →</button>
            </div>
          )}
        </section>
      </div>
    </div>
  )
}
