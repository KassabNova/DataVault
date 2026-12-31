// E13 task 4: /sellado (games), /sellado/<game> (sets + all), /sellado/<game>/<set> (products). Only what's in stock.
import { useEffect, useState } from 'react'
import { Link, useParams, useSearchParams } from 'react-router-dom'
import { api } from '../../services/api'
import { gameStyle, toCartItem, type ShopItem } from '../../components/shop/data'
import { ProductCard } from '../../components/shop/ui'
import { SetSymbol } from '../../components/shop/SetSymbol'
import { useToast } from '../../components/Toast'
import { useCart } from './ShopCart'

const SORTS: Record<string, string> = { name: 'Nombre', price_asc: 'Precio: menor a mayor', price_desc: 'Precio: mayor a menor', new: 'Recién llegado' }
const typeLabel = (t: string) => t.replace(/_/g, ' ').replace(/^./, c => c.toUpperCase())

export default function BrowseSealed() {
  const parts = (useParams()['*'] ?? '').replace(/^\/+|\/+$/g, '').split('/').filter(Boolean)
  const [params, setParams] = useSearchParams()
  const [games, setGames] = useState<{ game_id: string; name: string; products: number }[] | null>(null)
  const [sets, setSets] = useState<{ key: string; rows: { slug: string; code: string; name: string; released_at: string | null; icon_url: string | null; products: number }[] } | null>(null)
  const [page, setPage] = useState<{ key: string; data: { game: { name: string }; set: { slug: string; code: string; name: string; icon_url: string | null } | null
    total: number; page: number; per_page: number; items: ShopItem[]; facets: { type: { value: string; count: number }[] } } | null } | null>(null)
  const { addItem } = useCart()
  const toast = useToast()
  const game = parts[0]
  const set = parts[1]
  const key = `${parts.join('/')}?${params.toString()}`
  useEffect(() => { if (!game) api.get('/public/shop/browse/sealed/games').then(r => setGames(r.data)).catch(() => setGames([])) }, [game])
  useEffect(() => {
    if (!game || set) return
    api.get('/public/shop/browse/sealed/sets', { params: { game } }).then(r => setSets({ key: game, rows: r.data.sets })).catch(() => setSets({ key: game, rows: [] }))
  }, [game, set])
  useEffect(() => {
    if (!game) return
    let off = false
    api.get('/public/shop/browse/sealed/products', { params: { game, set, ...Object.fromEntries(params) } })
      .then(r => { if (!off) setPage({ key, data: r.data }) }).catch(() => { if (!off) setPage({ key, data: null }) })
    return () => { off = true }
  }, [key, game, set, params])
  const put = (k: string, v: string | null) => { const n = new URLSearchParams(params); if (v) n.set(k, v); else n.delete(k); if (k !== 'page') n.delete('page'); setParams(n) }
  const add = (i: ShopItem) => { addItem(toCartItem(i)); toast(`${i.name} → carrito`) }

  if (!game) return (
    <div className="py-6">
      <p className="font-s7-mono text-xs tracking-[0.3em] uppercase text-s7-cyan mb-2">// sellado</p>
      <h1 className="text-3xl font-bold text-white mb-6">Sellado por juego</h1>
      {!games ? <p className="text-gray-400">Cargando…</p> : (
        <div className="grid grid-cols-2 sm:grid-cols-3 lg:grid-cols-4 gap-3">{games.map(g => (
          <Link key={g.game_id} to={`/sellado/${g.game_id}`} className="s7-cut bg-s7-panel border border-s7-line hover:border-s7-neon p-5 min-h-28 flex flex-col justify-between">
            <span className="font-s7-mono text-xs tracking-widest" style={{ color: gameStyle(g.game_id).accent }}>{gameStyle(g.game_id).short}</span>
            <span><span className="block text-white font-bold">{g.name}</span><span className="text-xs text-gray-400">{g.products} productos</span></span>
          </Link>))}</div>)}
    </div>
  )
  if (!page || page.key !== key) return <p className="py-16 text-gray-400 text-center">Cargando…</p>
  if (!page.data) return (
    <div className="py-12 text-center"><p className="text-white font-semibold">No encontramos ese juego o set.</p>
      <Link to="/sellado" className="text-s7-neon text-sm">Ver todo el sellado →</Link></div>
  )
  const d = page.data
  const g = gameStyle(game)
  const pages = Math.max(1, Math.ceil(d.total / d.per_page))
  return (
    <div className="py-6">
      <nav className="font-s7-mono text-xs uppercase tracking-widest text-gray-500 mb-4 flex gap-2 flex-wrap">
        <Link to="/sellado" className="hover:text-white">Sellado</Link><span>/</span>
        {d.set ? <><Link to={`/sellado/${game}`} className="hover:text-white" style={{ color: g.accent }}>{g.short}</Link><span>/</span><span>{d.set.name}</span></> : <span style={{ color: g.accent }}>{g.short}</span>}
      </nav>
      <div className="flex flex-wrap items-end gap-3 mb-5">
        <h1 className="text-3xl font-bold text-white mr-auto">{d.set && <SetSymbol set={{ id: d.set.slug, name: d.set.name, code: d.set.code, icon_url: d.set.icon_url }} />} {d.set?.name ?? d.game.name}
          <span className="block text-sm font-normal text-gray-400 mt-1">{d.set ? `${d.game.name} · ` : ''}{d.total} productos sellados en existencia</span></h1>
        {d.set && <Link to={`/carta/${d.set.slug}?in_stock=1`} className="text-sm text-s7-neon">Singles de este set →</Link>}
        <select value={params.get('sort') ?? 'name'} onChange={e => put('sort', e.target.value === 'name' ? null : e.target.value)} className="bg-s7-night border border-s7-line px-3 py-1.5 text-sm text-white">
          {Object.entries(SORTS).map(([k, v]) => <option key={k} value={k}>{v}</option>)}
        </select>
      </div>
      {!set && sets && sets.key === game && sets.rows.length > 0 && (
        <div className="flex flex-wrap gap-2 mb-4">{sets.rows.map(x => (
          <Link key={x.slug} to={`/sellado/${x.slug}`} className="text-xs border border-s7-line hover:border-s7-neon px-2 py-1 text-gray-200"><SetSymbol set={{ id: x.slug, name: x.name, code: x.code, icon_url: x.icon_url }} /> {x.name} <span className="text-gray-500">{x.products}</span></Link>
        ))}</div>
      )}
      {d.facets.type.length > 1 && (
        <div className="flex flex-wrap gap-1 mb-4">{d.facets.type.map(t => (
          <button key={t.value} onClick={() => put('type', params.get('type') === t.value ? null : t.value)}
            className={`text-xs px-2 py-1 border ${params.get('type') === t.value ? 'border-s7-neon bg-s7-violet/30 text-white' : 'border-s7-line text-gray-300'}`}>{typeLabel(t.value)} <span className="text-gray-500">{t.count}</span></button>
        ))}</div>
      )}
      {d.items.length === 0 ? <p className="text-gray-400 border border-dashed border-s7-line p-10 text-center">No tenemos sellado de aquí en línea ahora.</p> : (
        <div className="grid grid-cols-2 sm:grid-cols-3 xl:grid-cols-4 gap-3">{d.items.map(i => <ProductCard key={i.id} item={i} onAdd={add} />)}</div>
      )}
      {pages > 1 && <div className="flex justify-center gap-3 mt-6 text-sm">
        <button disabled={d.page <= 1} onClick={() => put('page', String(d.page - 1))} className="border border-s7-line px-3 py-1.5 disabled:opacity-40">← Anterior</button>
        <span className="text-gray-400">Página {d.page} de {pages}</span>
        <button disabled={d.page >= pages} onClick={() => put('page', String(d.page + 1))} className="border border-s7-line px-3 py-1.5 disabled:opacity-40">Siguiente →</button></div>}
    </div>
  )
}
