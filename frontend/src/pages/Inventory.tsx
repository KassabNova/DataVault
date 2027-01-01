// Singles inventory (E1 task 11): single-card SKUs on the SKU API. Each row is
// one (card, condition, language, finish). Prices are tax-included shelf prices.
import { TrendBadge } from '../components/TrendBadge'
import { useTrends } from '../services/trends'
import { useCallback, useEffect, useState } from 'react'
import { FINISH_LABEL } from '../services/finish'
import { api } from '../services/api'
import { formatMXN, parseMXN } from '../services/money'
import { useGames } from '../services/games'
import { AddCardModal } from '../components/AddCardModal'
import { useConfirm } from '../components/ConfirmDialog'
import { useToast } from '../components/Toast'
import { errorText } from './pos/util'
import { MascotEmpty } from '../components/Mascot'

interface Single {
  locations?: { code: string; label: string | null; qty: number }[]
  id: number; code: string; name: string; card_id: string; game_id: string | null; condition: string; language: string
  finish: string; quantity: number; reserved_quantity: number; shelf_price_cents: number | null; cost_cents: number | null
  image_url: string | null; set_id?: string; collector_number?: string; rarity?: string | null; market_mxn_cents?: number | null
  marks?: string[]
}
const MARK_LABEL: Record<string, string> = { signed: 'Firmada', altered: 'Alterada' }
const PER_PAGE = 50
const CONDITIONS = ['NM', 'LP', 'MP', 'HP', 'DMG']
const FINISH: Record<string, string> = { ...FINISH_LABEL, normal: '' }
const field = 'border dark:border-gray-700 dark:bg-gray-800 rounded px-3 py-1.5 text-sm'

export default function Inventory() {
  const toast = useToast()
  const confirm = useConfirm()
  const games = useGames()
  const [filters, setFilters] = useState({ q: '', game: '', condition: '', sort: 'recent', all: false })
  const [page, setPage] = useState(1)
  const [rows, setRows] = useState<Single[]>([])
  const [total, setTotal] = useState(0)
  const [selected, setSelected] = useState<Set<number>>(new Set())
  const [editing, setEditing] = useState<number | null>(null)
  const [draft, setDraft] = useState({ quantity: '', price: '', marks: [] as string[] })
  const [showAdd, setShowAdd] = useState(false)
  const trends = useTrends(rows.map(r => r.card_id))

  const load = useCallback(() => {
    const params = { category: 'single', market: true, page, per_page: PER_PAGE, sort: filters.sort, in_stock: !filters.all,
      q: filters.q || undefined, game: filters.game || undefined, condition: filters.condition || undefined }
    api.get('/skus', { params }).then(r => { setRows(r.data.items); setTotal(r.data.total) }).catch(e => toast(errorText(e), 'error'))
  }, [page, filters, toast])
  useEffect(() => { const t = setTimeout(load, 250); return () => clearTimeout(t) }, [load])
  const setF = (patch: Partial<typeof filters>) => { setFilters(f => ({ ...f, ...patch })); setPage(1) }

  const setCount = async (s: Single, counted: number, note?: string) => {
    if (counted === s.quantity) return
    await api.post(`/skus/${s.id}/adjust`, { delta: counted - s.quantity, reason: 'adjust_count', note })
  }
  const save = async (s: Single) => {
    try {
      const qty = Number(draft.quantity)
      if (!Number.isInteger(qty) || qty < s.reserved_quantity) { toast(`Cantidad inválida${s.reserved_quantity ? ` (hay ${s.reserved_quantity} apartadas)` : ''}`, 'error'); return }
      const price = draft.price.trim() ? parseMXN(draft.price) : null
      if (price !== s.shelf_price_cents) await api.patch(`/skus/${s.id}`, { shelf_price_cents: price })
      if ([...draft.marks].sort().join() !== [...(s.marks ?? [])].sort().join()) await api.patch(`/skus/${s.id}`, { marks: draft.marks })
      await setCount(s, qty)
      setEditing(null); load()
    } catch (e) { toast(errorText(e), 'error') }
  }
  const remove = async (ids: number[]) => {
    if (!await confirm({ title: 'Quitar del inventario', danger: true, confirmText: 'Quitar',
      message: `La existencia de ${ids.length === 1 ? 'esta carta' : `${ids.length} cartas`} queda en 0. El historial se conserva.` })) return
    try {
      for (const s of rows.filter(r => ids.includes(r.id))) await setCount(s, s.reserved_quantity, 'quitada en Inventario')
      setSelected(new Set()); load(); toast('Quitado del inventario')
    } catch (e) { toast(errorText(e), 'error') }
  }
  const reprice = async (ids?: number[]) => {
    if (!ids && !await confirm({ title: 'Precio sugerido para todo', confirmText: 'Actualizar precios',
      message: 'Cambia el precio de todas las cartas en existencia al precio sugerido (mercado × regla × IVA, redondeado). Después hay que reimprimir las etiquetas que cambien.' })) return
    try {
      const { data } = await api.post('/skus/reprice', { sku_ids: ids })
      toast(`${data.updated} de ${data.checked} precios actualizados`); setSelected(new Set()); load()
    } catch (e) { toast(errorText(e), 'error') }
  }

  const pages = Math.max(1, Math.ceil(total / PER_PAGE))
  return (
    <div className="p-6">
      <div className="flex flex-wrap items-center gap-3 mb-4">
        <h1 className="text-2xl font-bold mr-auto">Cartas sueltas</h1>
        <a href="/api/v1/skus/export.csv?category=single" className="text-sm text-indigo-400 hover:underline">Exportar CSV</a>
        <button onClick={() => reprice()} className="border dark:border-gray-700 rounded px-3 py-2 text-sm">Precio sugerido para todo</button>
        <button onClick={() => setShowAdd(true)} className="bg-indigo-600 hover:bg-indigo-700 text-white font-semibold px-4 py-2 rounded text-sm">+ Agregar carta</button>
      </div>
      <div className="flex flex-wrap gap-2 mb-4">
        <input value={filters.q} onChange={e => setF({ q: e.target.value })} placeholder="Buscar por nombre o código" className={`${field} w-64`} />
        <select value={filters.game} onChange={e => setF({ game: e.target.value })} className={field}>
          <option value="">Todos los juegos</option>
          {games.map(g => <option key={g.id} value={g.id}>{g.label}</option>)}
        </select>
        <select value={filters.condition} onChange={e => setF({ condition: e.target.value })} className={field}>
          <option value="">Todas las condiciones</option>{CONDITIONS.map(c => <option key={c}>{c}</option>)}
        </select>
        <select value={filters.sort} onChange={e => setF({ sort: e.target.value })} className={field}>
          <option value="recent">Recientes</option><option value="name">Nombre</option><option value="price_desc">Precio ↓</option>
          <option value="price_asc">Precio ↑</option><option value="quantity">Existencia</option>
        </select>
        <label className="flex items-center gap-2 text-sm"><input type="checkbox" checked={filters.all} onChange={e => setF({ all: e.target.checked })} /> Incluir agotadas</label>
        <span className="text-sm text-gray-500 self-center ml-auto">{total} cartas</span>
      </div>
      {selected.size > 0 && (
        <div className="flex items-center gap-3 text-sm mb-3 bg-indigo-500/10 border border-indigo-500/30 rounded px-3 py-2">
          <span>{selected.size} seleccionadas</span>
          <button onClick={() => reprice([...selected])} className="text-indigo-400 hover:underline">Precio sugerido</button>
          <button onClick={() => remove([...selected])} className="text-red-400 hover:underline">Quitar</button>
          <button onClick={() => setSelected(new Set())} className="ml-auto text-gray-400">Limpiar</button>
        </div>
      )}
      <div className="bg-white dark:bg-gray-800 rounded overflow-x-auto">
        <table className="w-full text-sm">
          <thead><tr className="text-left text-xs text-gray-500 uppercase">
            <th className="p-3 w-8"><input type="checkbox" checked={rows.length > 0 && rows.every(r => selected.has(r.id))}
                onChange={e => setSelected(e.target.checked ? new Set(rows.map(r => r.id)) : new Set())} /></th>
            <th className="p-3">Carta</th><th className="p-3">Cond.</th><th className="p-3 text-right">Existencia</th>
            <th className="p-3 text-right">Precio</th><th className="p-3 text-right">Mercado</th><th className="p-3 text-right">Costo</th><th className="p-3"></th>
          </tr></thead>
          <tbody>
            {rows.map(s => {
              const below = s.shelf_price_cents !== null && s.market_mxn_cents && s.shelf_price_cents < s.market_mxn_cents
              return (
                <tr key={s.id} className={`border-t dark:border-gray-700 ${s.quantity === 0 ? 'opacity-50' : ''}`}>
                  <td className="p-3"><input type="checkbox" checked={selected.has(s.id)} onChange={() => setSelected(x => { const n = new Set(x); if (n.has(s.id)) n.delete(s.id); else n.add(s.id); return n })} /></td>
                  <td className="p-3">
                    <div className="flex items-center gap-2">
                      {s.image_url && <img src={s.image_url} alt="" className="w-8 rounded" loading="lazy" />}
                      <div>
                        <div className="font-medium">{s.name.split(" · ")[0]}{FINISH[s.finish] && <span className="ml-1 text-xs text-amber-300">✨ {FINISH[s.finish]}</span>}</div>
                        <div className="text-xs text-gray-500">{s.code} · {s.set_id?.split(':')[1]?.toUpperCase()} {s.collector_number} · {s.language.toUpperCase()}{s.rarity && ` · ${s.rarity}`}</div>
                        {s.locations?.length ? <div className="text-xs text-indigo-400">📍 {s.locations.map(l => `${l.code}${l.label ? ` (${l.label})` : ''} ×${l.qty}`).join(' · ')}</div> : null}
                      </div>
                    </div>
                  </td>
                  <td className="p-3">{s.condition}
                    {editing === s.id ? (
                      <div className="flex flex-col text-[11px] mt-1">{Object.entries(MARK_LABEL).map(([k, l]) => (
                        <label key={k} className="flex items-center gap-1"><input type="checkbox" checked={draft.marks.includes(k)}
                          onChange={e => setDraft(d => ({ ...d, marks: e.target.checked ? [...d.marks, k] : d.marks.filter(x => x !== k) }))} />{l}</label>))}</div>
                    ) : s.marks?.map(m => <span key={m} className="block text-[10px] font-bold uppercase text-cyan-500">{MARK_LABEL[m] ?? m}</span>)}
                  </td>
                  {editing === s.id ? (
                    <>
                      <td className="p-3 text-right"><input autoFocus value={draft.quantity} onChange={e => setDraft(d => ({ ...d, quantity: e.target.value }))} inputMode="numeric" className={`${field} w-16 text-right`} /></td>
                      <td className="p-3 text-right"><input value={draft.price} onChange={e => setDraft(d => ({ ...d, price: e.target.value }))} onKeyDown={e => e.key === 'Enter' && save(s)} inputMode="decimal" placeholder="$" className={`${field} w-24 text-right`} /></td>
                    </>
                  ) : (
                    <>
                      <td className="p-3 text-right">{s.quantity}{s.reserved_quantity > 0 && <div className="text-xs text-sky-400">{s.reserved_quantity} apartadas</div>}</td>
                      <td className={`p-3 text-right font-semibold ${below ? 'text-amber-400' : ''}`} title={below ? 'Debajo del mercado' : undefined}>{formatMXN(s.shelf_price_cents)}</td>
                    </>
                  )}
                  <td className="p-3 text-right text-gray-500">{formatMXN(s.market_mxn_cents)}<TrendBadge trends={trends} cardId={s.card_id} finish={s.finish} /></td>
                  <td className="p-3 text-right text-gray-500">{formatMXN(s.cost_cents)}</td>
                  <td className="p-3 text-right whitespace-nowrap">
                    {editing === s.id ? (
                      <><button onClick={() => save(s)} className="text-green-400 hover:underline text-xs mr-2">Guardar</button>
                        <button onClick={() => setEditing(null)} className="text-gray-400 hover:underline text-xs">Cancelar</button></>
                    ) : (
                      <><button onClick={() => { setEditing(s.id); setDraft({ quantity: String(s.quantity), price: s.shelf_price_cents !== null ? String(s.shelf_price_cents / 100) : '', marks: s.marks ?? [] }) }}
                                className="text-indigo-400 hover:underline text-xs mr-2">Editar</button>
                        {s.quantity > 0 && <button onClick={() => remove([s.id])} className="text-red-400 hover:underline text-xs">Quitar</button>}</>
                    )}
                  </td>
                </tr>
              )
            })}
            {rows.length === 0 && <tr><td colSpan={8}><MascotEmpty pose="wink" title="Sin cartas aquí" hint="Agrega una, usa el escáner o importa un CSV." /></td></tr>}
          </tbody>
        </table>
      </div>
      {pages > 1 && (
        <div className="flex justify-center items-center gap-3 mt-4 text-sm">
          <button disabled={page <= 1} onClick={() => setPage(p => p - 1)} className="px-3 py-1 border dark:border-gray-700 rounded disabled:opacity-30">Anterior</button>
          <span>{page} / {pages}</span>
          <button disabled={page >= pages} onClick={() => setPage(p => p + 1)} className="px-3 py-1 border dark:border-gray-700 rounded disabled:opacity-30">Siguiente</button>
        </div>
      )}
      {showAdd && <AddCardModal onClose={() => setShowAdd(false)} onAdded={load} />}
    </div>
  )
}
