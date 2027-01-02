// E17 «Mercado» (staff only): which cards are rising or falling on TCGplayer / Scryfall, and which cards in stock
// lost value. Prices are market prices: never shown to customers.
import { useCallback, useEffect, useState } from 'react'
import { api } from '../../services/api'
import { formatMXN } from '../../services/money'
import { finishName } from '../../services/finish'
import { useGames } from '../../services/games'
import { Modal } from '../pos/ShiftBar'
import { PriceChart } from '../../components/PriceChart'

interface Mover { series: number; card_id: string; name: string; game_id: string; set_code: string; set_name: string; number: string
  rarity: string | null; treatment: string | null; finish: string; slug: string | null; image: string | null; usd_cents: number
  ref_usd_cents: number | null; change_pct: number | null; min84_usd_cents: number; max84_usd_cents: number; mxn_cents: number; changed_on: string | null; in_stock: number }
interface Watch { sku_id: number; code: string; name: string; quantity: number; shelf_price_cents: number | null; card_id: string
  finish: string; usd_cents: number; ref_usd_cents: number; change_pct: number; mxn_cents: number }
interface Hist { today: string; series: { finish: string; source: string; rate: string; daily: { day: string; usd_cents: number }[]
  trend: { chg7_pct: number | null; chg28_pct: number | null; chg84_pct: number | null } | null }[] }

const field = 'bg-gray-50 dark:bg-gray-900 border dark:border-gray-700 rounded px-2 py-1.5 text-sm'
const usd = (c: number) => `US$${(c / 100).toFixed(2)}`
const pct = (n: number | null | undefined) => (n == null ? '—' : `${n > 0 ? '+' : ''}${n.toLocaleString('es-MX')} %`)
const WINDOWS: [number, string][] = [[7, '1 semana'], [28, '4 semanas'], [84, '12 semanas']]

function Chart({ card, onClose }: { card: { card_id: string; name: string; finish: string }; onClose: () => void }) {
  const [h, setH] = useState<Hist | null>(null)
  useEffect(() => { api.get<Hist>(`/market/history/${card.card_id}`, { params: { finish: card.finish } }).then(r => setH(r.data)).catch(() => setH({ today: '', series: [] })) }, [card])
  const s = h?.series.find(x => x.source === 'tcgcsv') ?? h?.series[0]
  return (
    <Modal title={`${card.name} · ${finishName(card.finish)}`} onClose={onClose} wide>
      {!h ? <p className="text-sm text-gray-500">Cargando…</p> : !s ? <p className="text-sm text-gray-500">Sin historial.</p> : (
        <>
          <PriceChart points={s.daily} rate={Number(s.rate)} today={h.today} />
          <p className="text-sm mt-2">1 sem {pct(s.trend?.chg7_pct)} · 4 sem {pct(s.trend?.chg28_pct)} · 12 sem {pct(s.trend?.chg84_pct)}
            <span className="text-xs text-gray-500"> · fuente {s.source === 'scryfall' ? 'Scryfall' : 'TCGplayer (TCGCSV)'}</span></p>
        </>
      )}
    </Modal>
  )
}

export default function Market() {
  const games = useGames()
  const [tab, setTab] = useState<'all' | 'up' | 'down' | 'stock'>('up')
  const [sort, setSort] = useState('')
  const [window_, setWindow] = useState(7)
  const [game, setGame] = useState('')
  const [minUsd, setMinUsd] = useState('2')
  const [maxPct, setMaxPct] = useState('300')
  const [q, setQ] = useState('')
  const [inStock, setInStock] = useState(false)
  const [setFilter, setSetFilter] = useState('')
  const [rarity, setRarity] = useState('')
  const [rarities, setRarities] = useState<string[]>([])
  useEffect(() => {
    if (!game) return
    api.get<string[]>('/market/rarities', { params: { game } }).then(r => setRarities(r.data)).catch(() => setRarities([]))
  }, [game])
  const [page, setPage] = useState(1)
  const [rows, setRows] = useState<{ items: Mover[]; total: number; since: string | null } | null>(null)
  const [watch, setWatch] = useState<{ items: Watch[]; drop_pct: number } | null>(null)
  const [chart, setChart] = useState<{ card_id: string; name: string; finish: string } | null>(null)

  const load = useCallback(() => {
    if (tab === 'stock') {
      api.get('/market/stock-watch', { params: { window: window_ } }).then(r => setWatch(r.data)).catch(() => setWatch({ items: [], drop_pct: 0 }))
      return
    }
    api.get('/market/movers', { params: { dir: tab, window: window_, game: game || undefined, q: q || undefined, in_stock: inStock || undefined, set: setFilter || undefined, rarity: rarity || undefined,
      min_cents: Math.round(Number(minUsd || 0) * 100), max_pct: Number(maxPct || 0), page, sort: sort || undefined } })
      .then(r => setRows(r.data)).catch(() => setRows({ items: [], total: 0, since: null }))
  }, [tab, window_, game, q, inStock, setFilter, rarity, minUsd, maxPct, page, sort])
  useEffect(() => { const t = setTimeout(load, 250); return () => clearTimeout(t) }, [load])
  const reset = <T,>(f: (v: T) => void) => (v: T) => { f(v); setPage(1) }
  const pages = rows ? Math.max(1, Math.ceil(rows.total / 50)) : 1

  return (
    <div className="p-4 lg:p-6 space-y-4">
      <div>
        <h1 className="text-2xl font-bold">Mercado</h1>
        <p className="text-sm text-gray-500">Cambios del precio de mercado de TCGplayer (vía TCGCSV), todos los juegos. Solo para el personal.
          {rows?.since && ` Historial desde ${new Date(rows.since + 'T12:00:00').toLocaleDateString('es-MX', { dateStyle: 'medium' })}.`}</p>
      </div>
      <div className="flex flex-wrap gap-2 items-center text-sm">
        {([['all', 'Todas'], ['up', '▲ Suben'], ['down', '▼ Bajan'], ['stock', 'Mi stock baja']] as const).map(([k, l]) => (
          <button key={k} onClick={() => { setTab(k); setPage(1) }} className={`px-3 py-1.5 rounded border dark:border-gray-600 ${tab === k ? 'bg-indigo-600 text-white border-indigo-600' : ''}`}>{l}</button>))}
        <select value={window_} onChange={e => reset(setWindow)(Number(e.target.value))} className={field}>{WINDOWS.map(([w, l]) => <option key={w} value={w}>{l}</option>)}</select>
        {tab !== 'stock' && <>
          <select value={game} onChange={e => { reset(setGame)(e.target.value); setRarity(''); if (!e.target.value) setRarities([]) }} className={field}><option value="">Todos los juegos</option>{games.map(g => <option key={g.id} value={g.id}>{g.label}</option>)}</select>
          <input value={q} onChange={e => reset(setQ)(e.target.value)} placeholder="Nombre" className={`${field} w-40`} />
          <input value={setFilter} onChange={e => reset(setSetFilter)(e.target.value)} placeholder="Set (código o nombre)" className={`${field} w-44`} title="Ej. dmu, ogn o «Radiance»" />
          <select value={rarity} onChange={e => reset(setRarity)(e.target.value)} className={field} disabled={!game} title={game ? '' : 'Elige un juego para filtrar por rareza'}>
            <option value="">Toda rareza</option>{rarities.map(r => <option key={r} value={r}>{r}</option>)}
          </select>
          <label title="El precio de hoy y el de referencia deben ser al menos esto (evita datos malos de cartas baratas)">Mín. US$<input value={minUsd} onChange={e => reset(setMinUsd)(e.target.value)} className={`${field} w-16 ml-1`} inputMode="decimal" /></label>
          {tab !== 'all' && <label title="Cambios más grandes se esconden: suelen ser errores de la fuente. 0 = sin límite">Máx. %<input value={maxPct} onChange={e => reset(setMaxPct)(e.target.value)} className={`${field} w-16 ml-1`} inputMode="numeric" /></label>}
          <label className="flex items-center gap-1"><input type="checkbox" checked={inStock} onChange={e => reset(setInStock)(e.target.checked)} />En existencia</label>
          <select value={sort} onChange={e => reset(setSort)(e.target.value)} className={field} title="Orden">
            <option value="">Orden: {tab === 'all' ? 'cambio' : tab === 'up' ? 'más sube' : 'más baja'}</option>
            <option value="name">Nombre</option><option value="price_desc">Precio: mayor</option><option value="price_asc">Precio: menor</option>
            <option value="change_desc">Cambio: mayor</option><option value="change_asc">Cambio: menor</option>
          </select>
        </>}
      </div>

      {tab === 'stock' ? (
        !watch ? <p className="text-sm text-gray-500">Cargando…</p> : watch.items.length === 0 ? <p className="text-sm text-gray-500">Ninguna carta en existencia bajó más de {watch.drop_pct} %.</p> : (
          <div className="bg-white dark:bg-gray-800 rounded shadow overflow-x-auto"><table className="w-full text-sm">
            <thead><tr className="text-left text-xs text-gray-500 uppercase"><th className="p-2">SKU</th><th className="p-2 text-right">Exist.</th><th className="p-2 text-right">Precio en tienda</th><th className="p-2 text-right">Mercado</th><th className="p-2 text-right">Cambio</th></tr></thead>
            <tbody>{watch.items.map(w => (
              <tr key={w.sku_id} className="border-t dark:border-gray-700 cursor-pointer hover:bg-gray-50 dark:hover:bg-gray-700/40"
                  onClick={() => setChart({ card_id: w.card_id, name: w.name.split(' · ')[0], finish: w.finish })}>
                <td className="p-2">{w.name}<span className="block text-xs text-gray-500">{w.code}</span></td><td className="p-2 text-right">{w.quantity}</td>
                <td className="p-2 text-right">{formatMXN(w.shelf_price_cents)}</td><td className="p-2 text-right">{usd(w.usd_cents)}<span className="block text-xs text-gray-500">{formatMXN(w.mxn_cents)}</span></td>
                <td className="p-2 text-right text-amber-500">{pct(w.change_pct)}<span className="block text-xs text-gray-500">desde {usd(w.ref_usd_cents)}</span></td>
              </tr>))}</tbody></table>
            <p className="text-xs text-gray-500 p-2">Revisa su precio en <a href="/tienda/repreciar" className="text-indigo-500">Repreciar</a>.</p></div>)
      ) : !rows ? <p className="text-sm text-gray-500">Cargando…</p> : rows.items.length === 0 ? <p className="text-sm text-gray-500">Nada con estos filtros.</p> : (
        <div className="bg-white dark:bg-gray-800 rounded shadow overflow-x-auto"><table className="w-full text-sm">
          <thead><tr className="text-left text-xs text-gray-500 uppercase"><th className="p-2">Carta</th><th className="p-2 text-right">Antes</th><th className="p-2 text-right">Hoy</th><th className="p-2 text-right">Cambio</th><th className="p-2 text-right" title="Mínimo y máximo de 12 semanas">12 sem</th><th className="p-2 text-right">Exist.</th></tr></thead>
          <tbody>{rows.items.map(r => (
            <tr key={r.series} onClick={() => setChart({ card_id: r.card_id, name: r.name, finish: r.finish })} className="border-t dark:border-gray-700 cursor-pointer hover:bg-gray-50 dark:hover:bg-gray-700/40">
              <td className="p-2"><div className="flex items-center gap-2">{r.image && <img src={r.image} alt="" className="w-8 rounded" loading="lazy" />}
                <div><span className="font-medium">{r.name}</span><span className="block text-xs text-gray-500">{r.set_code.toUpperCase()} #{r.number}{r.treatment ? ` · ${r.treatment}` : ''} · {finishName(r.finish)}{r.rarity ? ` · ${r.rarity}` : ''}</span></div></div></td>
              <td className="p-2 text-right text-gray-500">{r.ref_usd_cents != null ? usd(r.ref_usd_cents) : '—'}</td>
              <td className="p-2 text-right font-semibold">{usd(r.usd_cents)}<span className="block text-xs font-normal text-gray-500">{formatMXN(r.mxn_cents)}</span></td>
              <td className={`p-2 text-right font-semibold ${(r.change_pct ?? 0) > 0 ? 'text-green-500' : (r.change_pct ?? 0) < 0 ? 'text-red-500' : 'text-gray-500'}`}>{pct(r.change_pct)}</td>
              <td className="p-2 text-right text-xs text-gray-500">{usd(r.min84_usd_cents)} – {usd(r.max84_usd_cents)}</td>
              <td className="p-2 text-right">{r.in_stock || ''}</td>
            </tr>))}</tbody></table>
          {pages > 1 && <div className="flex gap-2 items-center text-sm p-2">
            <button disabled={page <= 1} onClick={() => setPage(p => p - 1)} className="px-2 py-1 border rounded dark:border-gray-600 disabled:opacity-40">←</button>
            <span>{page} / {pages} · {rows.total.toLocaleString('es-MX')}</span>
            <button disabled={page >= pages} onClick={() => setPage(p => p + 1)} className="px-2 py-1 border rounded dark:border-gray-600 disabled:opacity-40">→</button></div>}
        </div>
      )}
      {chart && <Chart card={chart} onClose={() => setChart(null)} />}
    </div>
  )
}
