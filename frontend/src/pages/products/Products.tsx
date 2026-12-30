// Products page (E1 task 9): every SKU except singles — list, filters,
// create (from sealed catalog or from scratch), edit, receive, adjust,
// movement history and shelf labels.
import { useCallback, useEffect, useState } from 'react'
import axios from 'axios'
import { api } from '../../services/api'
import { formatMXN, parseMXN } from '../../services/money'
import { useGames } from '../../services/games'
import { useToast } from '../../components/Toast'
import { useSession } from '../../app/session'
import { Modal } from '../pos/ShiftBar'
import { errorText } from '../pos/util'
import { Label } from './Label'
import { PriceBox, type PriceChoice } from './PriceBox'
import { shrinkImage } from '../../services/images'
import { BoardGameFields } from './BoardGameFields'

interface Sku {
  id: number; code: string; name: string; category_id: string; game_id: string | null; shelf_price_cents: number | null
  cost_cents: number | null; quantity: number; reserved_quantity: number; tracked: boolean; low_stock_threshold: number | null
  low_stock: boolean; active: boolean; barcodes: string[]; quick_button: boolean; quick_sort: number | null
  available_online: boolean; online_quantity: number; image_url: string | null; notes: string | null
  tax: { id: string; name: string; rate_bp: number; overridden?: boolean }
  price_basis: 'market' | 'cost' | null; markup_bp: number | null; catalog_product_id?: string | null
  made_to_order?: boolean; lead_time_days?: number | null; subtype?: string | null
}
interface Movement { id: number; delta: number; quantity_after: number; reason: string; note: string | null; unit_cost_cents: number | null; created_at: string | null }
interface Category { id: string; name: string }

const REASONS: Record<string, string> = {
  adjust_count: 'Conteo', adjust_damaged: 'Dañado', adjust_lost: 'Perdido', adjust_found: 'Encontrado', adjust_personal: 'Uso interno',
  sale: 'Venta', return: 'Devolución', void: 'Anulación', receive: 'Entrada', order_reserve: 'Apartado', order_release: 'Liberado',
  order_pickup: 'Entregado', intake: 'Escaneo', initial: 'Inicial', trade_in: 'Compra', import: 'Importación',
}
const field = 'w-full bg-gray-50 dark:bg-gray-900 border dark:border-gray-700 rounded px-3 py-2 text-sm'
const fieldAuto = field.replace('w-full ', '')
const btn = 'bg-indigo-600 hover:bg-indigo-700 text-white font-semibold rounded px-4 py-2 text-sm disabled:opacity-50'

export default function Products() {
  const toast = useToast()
  const { isOwner } = useSession()
  const games = useGames()
  const [cats, setCats] = useState<Category[]>([])
  const [filters, setFilters] = useState({ q: '', category: '', game: '', low: false, inactive: false })
  const [rows, setRows] = useState<Sku[]>([])
  const [total, setTotal] = useState(0)
  const [selected, setSelected] = useState<Set<number>>(new Set())
  const [editing, setEditing] = useState<Sku | null>(null)
  const [creating, setCreating] = useState<'catalog' | 'scratch' | null>(null)
  const [labels, setLabels] = useState<Sku[] | null>(null)
  const [check, setCheck] = useState<{ alert: number; byId: Map<number, PriceCheckRow> }>({ alert: 10, byId: new Map() })
  const [onlyFlagged, setOnlyFlagged] = useState(() => new URLSearchParams(window.location.search).has('revisar'))

  useEffect(() => { api.get<Category[]>('/sku-categories').then(r => setCats(r.data.filter(c => c.id !== 'single'))).catch(() => {}) }, [])
  const load = useCallback(() => {
    const params: Record<string, string | boolean | number> = { per_page: 200,
      category: filters.category || cats.map(c => c.id).join(','), active: !filters.inactive }
    if (filters.q) params.q = filters.q
    if (filters.game) params.game = filters.game
    if (filters.low) params.low_stock = true
    if (!params.category) return
    api.get('/skus', { params }).then(r => {
      setRows(r.data.items); setTotal(r.data.total)
      const ids = (r.data.items as Sku[]).map(s => s.id)
      if (ids.length) api.post('/skus/price-check', { sku_ids: ids })
        .then(c => setCheck({ alert: c.data.alert_pct, byId: new Map((c.data.rows as PriceCheckRow[]).map(x => [x.id, x])) })).catch(() => {})
    }).catch(e => toast(errorText(e), 'error'))
  }, [filters, cats, toast])
  useEffect(() => { const t = setTimeout(load, 250); return () => clearTimeout(t) }, [load])

  const toggle = (id: number) => setSelected(s => { const n = new Set(s); if (n.has(id)) n.delete(id); else n.add(id); return n })
  const catName = (id: string) => cats.find(c => c.id === id)?.name ?? id
  const flagged = rows.filter(r => check.byId.get(r.id)?.flag)
  const shown = onlyFlagged ? flagged : rows
  const applySuggested = async (ids: number[]) => {
    if (!confirm(`¿Cambiar el precio de ${ids.length} producto${ids.length > 1 ? 's' : ''} al sugerido? Revisa antes las etiquetas en el anaquel.`)) return
    try { const { data } = await api.post('/skus/reprice', { sku_ids: ids }); toast(`Se actualizaron ${data.updated} precios`); setSelected(new Set()); load() }
    catch (e) { toast(errorText(e), 'error') }
  }
  /** Owner only: delete products created by mistake. Ones with sales, orders or other history are refused. */
  const removeSelected = async () => {
    const picked = rows.filter(r => selected.has(r.id))
    if (!confirm(`¿Borrar ${picked.length} producto${picked.length > 1 ? 's' : ''}? Se borran también su existencia y sus movimientos. No se puede deshacer.\n\n${picked.map(r => `· ${r.code} ${r.name}`).join('\n')}`)) return
    let ok = 0
    const refused: string[] = []
    for (const r of picked) {
      try { await api.delete(`/admin/skus/${r.id}`); ok++ } catch (e) { refused.push(errorText(e)) }
    }
    if (ok) toast(`Se borraron ${ok} producto${ok > 1 ? 's' : ''}`)
    refused.forEach(m => toast(m, 'error'))
    setSelected(new Set()); load()
  }

  return (
    <div className="p-6">
      <div className="flex flex-wrap items-center gap-3 mb-4">
        <h1 className="text-2xl font-bold mr-auto">Productos</h1>
        {selected.size > 0 && <button onClick={() => setLabels(rows.filter(r => selected.has(r.id)))} className="border dark:border-gray-700 rounded px-3 py-2 text-sm">Imprimir {selected.size} etiqueta{selected.size > 1 ? 's' : ''}</button>}
        {selected.size > 0 && <button onClick={() => applySuggested([...selected])} className="border dark:border-gray-700 rounded px-3 py-2 text-sm">Usar sugerido en {selected.size}</button>}
        {isOwner && selected.size > 0 && <button onClick={removeSelected} className="border border-red-500/60 text-red-500 rounded px-3 py-2 text-sm hover:bg-red-500/10">Borrar {selected.size}</button>}
        <button onClick={() => setCreating('catalog')} className="border dark:border-gray-700 rounded px-3 py-2 text-sm">+ Desde catálogo sellado</button>
        <button onClick={() => setCreating('scratch')} className={btn}>+ Nuevo producto</button>
      </div>
      <div className="flex flex-wrap gap-2 mb-4">
        <input value={filters.q} onChange={e => setFilters(f => ({ ...f, q: e.target.value }))} placeholder="Buscar por nombre, código o código de barras" className={`${fieldAuto} w-full max-w-sm`} />
        <select value={filters.category} onChange={e => setFilters(f => ({ ...f, category: e.target.value }))} className={fieldAuto}>
          <option value="">Todas las categorías</option>{cats.map(c => <option key={c.id} value={c.id}>{c.name}</option>)}
        </select>
        <select value={filters.game} onChange={e => setFilters(f => ({ ...f, game: e.target.value }))} className={fieldAuto}>
          <option value="">Todos los juegos</option>{games.map(g => <option key={g.id} value={g.id}>{g.name}</option>)}
        </select>
        <label className="flex items-center gap-2 text-sm"><input type="checkbox" checked={filters.low} onChange={e => setFilters(f => ({ ...f, low: e.target.checked }))} /> Stock bajo</label>
        <label className="flex items-center gap-2 text-sm"><input type="checkbox" checked={filters.inactive} onChange={e => setFilters(f => ({ ...f, inactive: e.target.checked }))} /> Inactivos</label>
        <label className={`flex items-center gap-2 text-sm ${flagged.length ? 'text-amber-500' : ''}`}><input type="checkbox" checked={onlyFlagged} onChange={e => setOnlyFlagged(e.target.checked)} />
          Por revisar (±{check.alert} %){flagged.length ? ` · ${flagged.length}` : ''}</label>
        {onlyFlagged && flagged.length > 0 && <button onClick={() => setSelected(new Set(flagged.map(r => r.id)))} className="text-xs text-indigo-500 hover:underline">seleccionar todos</button>}
        <span className="text-sm text-gray-500 self-center ml-auto">{total} productos</span>
      </div>
      <div className="bg-white dark:bg-gray-800 rounded overflow-x-auto">
        <table className="w-full text-sm">
          <thead><tr className="text-left text-xs text-gray-500 uppercase">
            <th className="p-3 w-8"><input type="checkbox" checked={rows.length > 0 && rows.every(r => selected.has(r.id))}
              onChange={e => setSelected(e.target.checked ? new Set(rows.map(r => r.id)) : new Set())} /></th>
            <th className="p-3">Producto</th><th className="p-3">Categoría</th><th className="p-3 text-right">Precio</th>
            <th className="p-3 text-right" title="Precio sugerido hoy con el mercado, el margen y el impuesto de cada producto">Sugerido</th>
            <th className="p-3 text-right">Costo</th><th className="p-3 text-right">Existencia</th><th className="p-3"></th>
          </tr></thead>
          <tbody>
            {shown.map(r => (
              <tr key={r.id} className="border-t dark:border-gray-700 hover:bg-gray-50 cursor-pointer" onClick={() => setEditing(r)}>
                <td className="p-3" onClick={e => e.stopPropagation()}><input type="checkbox" checked={selected.has(r.id)} onChange={() => toggle(r.id)} /></td>
                <td className="p-3"><p className="font-medium">{r.name}</p><p className="text-xs text-gray-500">{r.code}{r.barcodes.length ? ` · ${r.barcodes[0]}` : ''}{r.quick_button ? ' · botón rápido' : ''}</p></td>
                <td className="p-3 text-gray-500">{catName(r.category_id)}</td>
                <td className="p-3 text-right font-semibold">{formatMXN(r.shelf_price_cents)}</td>
                <td className="p-3 text-right whitespace-nowrap" onClick={e => e.stopPropagation()}><Suggested c={check.byId.get(r.id)} onUse={() => applySuggested([r.id])} /></td>
                <td className="p-3 text-right text-gray-500">{formatMXN(r.cost_cents)}</td>
                <td className={`p-3 text-right ${r.low_stock ? 'text-red-500 font-semibold' : ''}`}>{r.tracked ? r.quantity : '—'}{r.reserved_quantity ? <span className="text-xs text-gray-500"> ({r.reserved_quantity} apart.)</span> : null}</td>
                <td className="p-3 text-xs text-gray-500">{!r.active ? 'inactivo' : r.available_online ? 'en línea' : ''}</td>
              </tr>
            ))}
            {shown.length === 0 && <tr><td colSpan={8} className="p-8 text-center text-gray-500">Sin productos con estos filtros.</td></tr>}
          </tbody>
        </table>
      </div>

      {editing && <EditDialog sku={editing} cats={cats} onClose={() => setEditing(null)} onSaved={s => { setEditing(s); load() }} onLabel={s => setLabels([s])}
        onDeleted={() => { setEditing(null); load() }} canDelete={isOwner} />}
      {creating && <CreateDialog mode={creating} cats={cats} onClose={() => setCreating(null)} onCreated={s => { setCreating(null); load(); setEditing(s) }} />}
      {labels && <LabelsDialog skus={labels} onClose={() => setLabels(null)} />}
    </div>
  )
}

interface PriceCheckRow { id: number; current_cents: number | null; suggested_cents: number | null; available: boolean; basis: string | null; diff_pct: number | null; flag: 'up' | 'down' | 'no_price' | null; stale: boolean }

function Suggested({ c, onUse }: { c?: PriceCheckRow; onUse: () => void }) {
  if (!c) return <span className="text-gray-400">…</span>
  if (!c.available) return <span className="text-gray-400" title="Sin precio de mercado ni costo">—</span>
  const badge = c.flag === 'up' ? 'bg-red-500/15 text-red-500' : c.flag === 'down' ? 'bg-amber-500/15 text-amber-500' : c.flag === 'no_price' ? 'bg-indigo-500/15 text-indigo-400' : 'text-gray-500'
  return (
    <span className="inline-flex items-center gap-2">
      <span className={c.flag ? 'font-semibold' : 'text-gray-500'} title={c.basis === 'cost' ? 'Sobre costo' : 'Sobre mercado'}>{formatMXN(c.suggested_cents)}{c.stale ? ' *' : ''}</span>
      {c.flag === 'no_price' ? <span className={`text-xs px-1.5 py-0.5 rounded ${badge}`}>sin precio</span>
        : c.diff_pct !== null && <span className={`text-xs px-1.5 py-0.5 rounded ${badge}`} title={c.flag === 'up' ? 'El mercado subió: estás abajo' : c.flag === 'down' ? 'El mercado bajó: estás arriba' : ''}>
          {c.flag === 'up' ? '▲' : c.flag === 'down' ? '▼' : ''}{c.diff_pct > 0 ? '+' : ''}{c.diff_pct.toLocaleString('es-MX')} %</span>}
      {c.flag && <button onClick={onUse} className="text-xs text-indigo-500 hover:underline">usar</button>}
    </span>
  )
}

function CreateDialog({ mode, cats, onClose, onCreated }: { mode: 'catalog' | 'scratch'; cats: Category[]; onClose: () => void; onCreated: (s: Sku) => void }) {
  const toast = useToast()
  const games = useGames()
  const [form, setForm] = useState({ category_id: 'drink', name: '', price: '', cost: '', quantity: '0', barcode: '', low: '', game_id: '', quick: false })
  const [game, setGame] = useState(games[0]?.id ?? 'riftbound')
  const [q, setQ] = useState('')
  const [products, setProducts] = useState<{ id: string; name: string; image_url: string | null; product_type: string }[]>([])
  const [picked, setPicked] = useState<{ id: string; name: string; image_url: string | null } | null>(null)
  const [choice, setChoice] = useState<PriceChoice>({ basis: null, markup_bp: null, tax_category_id: null })
  const [costWithTax, setCostWithTax] = useState(false)
  const set = (k: keyof typeof form) => (e: React.ChangeEvent<HTMLInputElement | HTMLSelectElement>) =>
    setForm(f => ({ ...f, [k]: e.target.type === 'checkbox' ? (e.target as HTMLInputElement).checked : e.target.value }))

  useEffect(() => {
    if (mode !== 'catalog') return
    const t = setTimeout(() => {
      api.get('/catalog-products', { params: { game, q: q || undefined, per_page: 30 } }).then(r => setProducts(r.data.items ?? r.data)).catch(() => setProducts([]))
    }, 250)
    return () => clearTimeout(t)
  }, [mode, game, q])

  const [busy, setBusy] = useState(false)
  const create = async (body: Record<string, unknown>) => {
    if (busy) return   // one click, one product (double clicks created duplicates)
    setBusy(true)
    try { const { data } = await api.post('/skus', body); toast(`Creado ${data.code}`); onCreated(data) } catch (e) {
      const dup = axios.isAxiosError(e) && e.response?.status === 409 ? e.response.data?.detail?.sku_id : null
      toast(errorText(e), 'error')
      if (dup) api.get(`/skus/${dup}`).then(r => onCreated(r.data.sku ?? r.data)).catch(() => {})   // open the one that exists
    } finally { setBusy(false) }
  }
  /** Cost as typed, made pre-tax when the box says it includes IVA (16 %). */
  const costNet = () => { const c = parseMXN(form.cost); return c === null ? null : costWithTax ? Math.round(c / 1.16) : c }
  const pricing = { price_basis: choice.basis, markup_bp: choice.markup_bp, tax_category_id: choice.tax_category_id }
  const fromCatalog = () => picked && create({
    source: 'catalog_product', catalog_product_id: picked.id, shelf_price_cents: parseMXN(form.price), cost_cents: costNet(),
    quantity: Number(form.quantity) || 0, ...pricing,
  })
  const fromScratch = () => create({
    source: 'scratch', category_id: form.category_id, name: form.name, game_id: form.game_id || null, ...pricing,
    shelf_price_cents: parseMXN(form.price), cost_cents: costNet(), quantity: Number(form.quantity) || 0,
    barcodes: form.barcode.trim() ? [form.barcode.trim()] : [], low_stock_threshold: form.low ? Number(form.low) : null, quick_button: form.quick,
  })

  if (mode === 'catalog' && picked) return (
    <Modal title="Agregar sellado del catálogo" onClose={onClose} wide>
      <div className="flex gap-3 items-start mb-3">
        {picked.image_url && <img src={picked.image_url} alt="" className="w-20 h-20 object-contain" />}
        <div className="flex-1"><p className="font-semibold">{picked.name}</p><button onClick={() => setPicked(null)} className="text-xs text-indigo-500 hover:underline">← elegir otro</button></div>
      </div>
      <div className="grid grid-cols-3 gap-3 mb-3">
        <label className="text-xs text-gray-500">Precio al público (impuesto incl.)<input inputMode="decimal" value={form.price} onChange={set('price')} className={field} /></label>
        <label className="text-xs text-gray-500">Costo unitario<input inputMode="decimal" value={form.cost} onChange={set('cost')} className={field} />
            <span className="flex items-center gap-1 mt-1"><input type="checkbox" checked={costWithTax} onChange={e => setCostWithTax(e.target.checked)} /> incluye IVA</span></label>
        <label className="text-xs text-gray-500">Existencia inicial<input type="number" min={0} value={form.quantity} onChange={set('quantity')} className={field} /></label>
      </div>
      <PriceBox source={{ preview: { category_id: 'sealed', catalog_product_id: picked.id, cost_cents: costNet() } }} choice={choice} onChoice={setChoice}
        onUse={c => setForm(f => ({ ...f, price: String(c / 100) }))} />
      <button disabled={busy || parseMXN(form.price) === null} onClick={fromCatalog} className={`${btn} w-full mt-3`}>Crear</button>
    </Modal>
  )
  if (mode === 'catalog') return (
    <Modal title="Agregar sellado del catálogo" onClose={onClose} wide>
      <div className="flex gap-2 mb-3">
        <select value={game} onChange={e => setGame(e.target.value)} className={fieldAuto}>{games.map(g => <option key={g.id} value={g.id}>{g.name}</option>)}</select>
        <input autoFocus value={q} onChange={e => setQ(e.target.value)} placeholder="Booster box, bundle, deck…" className={field} />
      </div>
      <div className="grid grid-cols-2 sm:grid-cols-3 gap-2 max-h-[55vh] overflow-y-auto">
        {products.map(p => (
          <button key={p.id} disabled={busy} onClick={() => { setPicked(p); setForm(f => ({ ...f, price: '', cost: '', quantity: '0' })) }}
                  className="border dark:border-gray-700 hover:border-indigo-500 rounded p-2 text-left text-sm">
            {p.image_url && <img src={p.image_url} alt="" className="w-full h-24 object-contain mb-1" />}
            <span className="line-clamp-2">{p.name}</span>
          </button>
        ))}
        {products.length === 0 && <p className="col-span-full text-sm text-gray-500 p-4">Sin resultados.</p>}
      </div>
      <p className="text-xs text-gray-500 mt-3">Elige el producto; en el siguiente paso decides el precio, el margen y el impuesto.</p>
    </Modal>
  )
  return (
    <Modal title="Nuevo producto" onClose={onClose}>
      <div className="space-y-3">
        <div className="grid grid-cols-2 gap-3">
          <label className="text-xs text-gray-500">Categoría<select value={form.category_id} onChange={set('category_id')} className={field}>{cats.map(c => <option key={c.id} value={c.id}>{c.name}</option>)}</select></label>
          <label className="text-xs text-gray-500">Juego (opcional)<select value={form.game_id} onChange={set('game_id')} className={field}><option value="">—</option>{games.map(g => <option key={g.id} value={g.id}>{g.name}</option>)}</select></label>
        </div>
        <label className="text-xs text-gray-500 block">Nombre<input autoFocus value={form.name} onChange={set('name')} className={field} /></label>
        <div className="grid grid-cols-3 gap-3">
          <label className="text-xs text-gray-500">Precio al público (IVA incl.)<input inputMode="decimal" value={form.price} onChange={set('price')} className={field} /></label>
          <label className="text-xs text-gray-500">Costo unitario<input inputMode="decimal" value={form.cost} onChange={set('cost')} className={field} />
            <span className="flex items-center gap-1 mt-1"><input type="checkbox" checked={costWithTax} onChange={e => setCostWithTax(e.target.checked)} /> incluye IVA</span></label>
          <label className="text-xs text-gray-500">Existencia inicial<input type="number" min={0} value={form.quantity} onChange={set('quantity')} className={field} /></label>
        </div>
        <PriceBox source={{ preview: { category_id: form.category_id, game_id: form.game_id || null, cost_cents: costNet() } }} choice={choice} onChoice={setChoice}
          onUse={c => setForm(f => ({ ...f, price: String(c / 100) }))} />
        <div className="grid grid-cols-2 gap-3">
          <label className="text-xs text-gray-500">Código de barras del fabricante<input value={form.barcode} onChange={set('barcode')} placeholder="Escanéalo aquí" className={field} /></label>
          <label className="text-xs text-gray-500">Avisar con stock ≤<input type="number" min={0} value={form.low} onChange={set('low')} className={field} /></label>
        </div>
        <label className="flex items-center gap-2 text-sm"><input type="checkbox" checked={form.quick} onChange={set('quick')} /> Botón rápido en la caja</label>
        <p className="text-xs text-gray-500">Servicios no llevan inventario. Sin código de barras se imprime una etiqueta con el código interno.</p>
        <button disabled={busy || !form.name.trim() || parseMXN(form.price) === null} onClick={fromScratch} className={`${btn} w-full`}>Crear</button>
      </div>
    </Modal>
  )
}

function EditDialog({ sku, cats, onClose, onSaved, onLabel, onDeleted, canDelete }: {
  sku: Sku; cats: Category[]; onClose: () => void; onSaved: (s: Sku) => void; onLabel: (s: Sku) => void; onDeleted: () => void; canDelete: boolean
}) {
  const toast = useToast()
  const [form, setForm] = useState({
    name: sku.name, category_id: sku.category_id, price: sku.shelf_price_cents !== null ? String(sku.shelf_price_cents / 100) : '',
    low: sku.low_stock_threshold !== null ? String(sku.low_stock_threshold) : '', barcodes: sku.barcodes.join(', '),
    quick: sku.quick_button, quick_sort: sku.quick_sort !== null ? String(sku.quick_sort) : '', active: sku.active,
    online: sku.available_online, online_qty: String(sku.online_quantity), notes: sku.notes ?? '',
    mto: !!sku.made_to_order, lead: sku.lead_time_days != null ? String(sku.lead_time_days) : '', subtype: sku.subtype ?? '',
  })
  const [movements, setMovements] = useState<Movement[]>([])
  const [recv, setRecv] = useState({ qty: '', cost: '', withTax: false })
  const [adj, setAdj] = useState({ delta: '', reason: 'adjust_count', note: '' })
  const [choice, setChoice] = useState<PriceChoice>({ basis: sku.price_basis, markup_bp: sku.markup_bp, tax_category_id: sku.tax.overridden ? sku.tax.id : null })
  const set = (k: keyof typeof form) => (e: React.ChangeEvent<HTMLInputElement | HTMLSelectElement>) =>
    setForm(f => ({ ...f, [k]: e.target.type === 'checkbox' ? (e.target as HTMLInputElement).checked : e.target.value }))

  const refresh = useCallback(() => api.get(`/skus/${sku.id}`).then(r => setMovements(r.data.movements)).catch(() => {}), [sku.id])
  useEffect(() => {
    refresh()
  }, [sku.id, refresh])

  const save = async () => {
    try {
      const { data } = await api.patch(`/skus/${sku.id}`, {
        name: form.name, category_id: form.category_id, shelf_price_cents: parseMXN(form.price),
        price_basis: choice.basis, markup_bp: choice.markup_bp, tax_category_id: choice.tax_category_id,
        low_stock_threshold: form.low === '' ? null : Number(form.low), barcodes: form.barcodes.split(/[,\s]+/).filter(Boolean),
        quick_button: form.quick, quick_sort: form.quick_sort === '' ? null : Number(form.quick_sort), active: form.active,
        available_online: form.online, online_quantity: Number(form.online_qty) || 0, notes: form.notes || null,
        ...(form.category_id === 'printed_3d' ? { made_to_order: form.mto, lead_time_days: form.lead === '' ? null : Number(form.lead), subtype: form.subtype || null } : {}),
      })
      toast('Guardado'); onSaved(data)
    } catch (e) { toast(errorText(e), 'error') }
  }
  const [uploading, setUploading] = useState(false)
  const uploadPhoto = async (file: File | undefined) => {
    if (!file) return
    setUploading(true)
    try {
      const body = new FormData(); body.append('image', await shrinkImage(file, 2000), 'foto.jpg')
      const { data } = await api.post(`/skus/${sku.id}/image`, body); toast('Foto guardada'); onSaved(data)
    } catch (e) { toast(errorText(e), 'error') } finally { setUploading(false) }
  }
  const remove = async () => {
    if (!confirm(`¿Borrar ${sku.code} ${sku.name}? Se borran también su existencia (${sku.quantity}) y sus movimientos. No se puede deshacer.`)) return
    try { await api.delete(`/admin/skus/${sku.id}`); toast(`Se borró ${sku.code}`); onDeleted() } catch (e) { toast(errorText(e), 'error') }
  }
  const receive = async () => {
    try {
      const { data } = await api.post(`/skus/${sku.id}/receive`, { quantity: Number(recv.qty), unit_cost_cents: (c => c === null ? null : recv.withTax ? Math.round(c / 1.16) : c)(parseMXN(recv.cost)) })
      toast(`Entrada de ${recv.qty}`); setRecv({ qty: '', cost: '', withTax: false }); onSaved(data); refresh()
    } catch (e) { toast(errorText(e), 'error') }
  }
  const adjust = async () => {
    try {
      const { data } = await api.post(`/skus/${sku.id}/adjust`, { delta: Number(adj.delta), reason: adj.reason, note: adj.note || null })
      toast('Ajuste registrado'); setAdj(a => ({ ...a, delta: '', note: '' })); onSaved(data); refresh()
    } catch (e) { toast(errorText(e), 'error') }
  }

  return (
    <Modal title={`${sku.code} · ${sku.name}`} onClose={onClose} wide>
      <div className="grid sm:grid-cols-2 gap-3">
        <div className="sm:col-span-2 flex items-center gap-4">
          <div className="w-24 h-24 shrink-0 rounded border dark:border-gray-700 bg-gray-100 dark:bg-gray-900 flex items-center justify-center overflow-hidden">
            {sku.image_url ? <img src={sku.image_url} alt="" className="max-w-full max-h-full object-contain" /> : <span className="text-xs text-gray-500">Sin foto</span>}
          </div>
          <label className="text-sm border dark:border-gray-700 rounded px-3 py-2 cursor-pointer hover:border-indigo-500">
            {uploading ? 'Subiendo…' : sku.image_url ? 'Cambiar foto' : 'Subir foto'}
            <input type="file" accept="image/jpeg,image/png,image/webp" className="hidden" disabled={uploading} onChange={e => { uploadPhoto(e.target.files?.[0]); e.target.value = '' }} />
          </label>
          <span className="text-xs text-gray-500">Se ve en la tienda en línea y en el Taller. Se reduce a 2000 px antes de subirla.</span>
        </div>
        <label className="text-xs text-gray-500 sm:col-span-2">Nombre<input value={form.name} onChange={set('name')} className={field} /></label>
        <label className="text-xs text-gray-500">Precio al público (impuesto incluido)
          <input inputMode="decimal" value={form.price} onChange={set('price')} className={field} />
        </label>
        <label className="text-xs text-gray-500">Categoría<select value={form.category_id} onChange={set('category_id')} className={field}>{cats.map(c => <option key={c.id} value={c.id}>{c.name}</option>)}</select></label>
        <div className="sm:col-span-2">
          <PriceBox source={{ skuId: sku.id }} choice={choice} onChoice={setChoice} categoryTaxName={sku.tax.overridden ? undefined : sku.tax.name}
            onUse={c => setForm(f => ({ ...f, price: String(c / 100) }))} />
          <p className="text-[11px] text-gray-500 mt-1">Guarda para que el margen, la base y el impuesto queden en este producto (también los usa «Actualizar precios»).</p>
        </div>
        <label className="text-xs text-gray-500">Códigos de barras (separados por coma)<input value={form.barcodes} onChange={set('barcodes')} className={field} /></label>
        <label className="text-xs text-gray-500">Avisar con stock ≤<input type="number" min={0} value={form.low} onChange={set('low')} className={field} /></label>
        <div className="flex flex-wrap gap-4 text-sm sm:col-span-2">
          <label className="flex items-center gap-2"><input type="checkbox" checked={form.quick} onChange={set('quick')} /> Botón rápido</label>
          {form.quick && <label className="flex items-center gap-2 text-xs text-gray-500">orden <input type="number" value={form.quick_sort} onChange={set('quick_sort')} className={`${fieldAuto} w-16`} /></label>}
          <label className="flex items-center gap-2"><input type="checkbox" checked={form.online} onChange={set('online')} /> En tienda en línea</label>
          {form.online && <label className="flex items-center gap-2 text-xs text-gray-500">unidades en línea <input type="number" min={0} value={form.online_qty} onChange={set('online_qty')} className={`${fieldAuto} w-20`} /></label>}
          <label className="flex items-center gap-2"><input type="checkbox" checked={form.active} onChange={set('active')} /> Activo</label>
        </div>
        {sku.category_id === 'board_game' && <BoardGameFields skuId={sku.id} />}
        {form.category_id === 'printed_3d' && (
          <div className="sm:col-span-2 flex flex-wrap items-end gap-4 text-sm border dark:border-gray-700 rounded p-3">
            <span className="text-xs text-gray-500 w-full">Taller 3D: se muestra en /taller</span>
            <label className="text-xs text-gray-500">Tipo<select value={form.subtype} onChange={set('subtype')} className={`${fieldAuto} block mt-1`}>
              <option value="">—</option><option value="inserto">Inserto</option><option value="organizador">Organizador</option><option value="pieza">Pieza / repuesto</option></select></label>
            <label className="flex items-center gap-2"><input type="checkbox" checked={form.mto} onChange={set('mto')} /> Sobre pedido (se imprime al pedirlo)</label>
            {form.mto && <label className="text-xs text-gray-500">Días de entrega<input type="number" min={0} max={120} value={form.lead} onChange={set('lead')} className={`${fieldAuto} block w-20 mt-1`} /></label>}
          </div>
        )}
        <div className="sm:col-span-2 flex gap-2">
          <button onClick={save} className={btn}>Guardar</button>
          <button onClick={() => onLabel(sku)} className="border dark:border-gray-700 rounded px-4 py-2 text-sm">Etiqueta</button>
          {canDelete && <button onClick={remove} className="ml-auto border border-red-500/60 text-red-500 rounded px-4 py-2 text-sm hover:bg-red-500/10" title="Solo para productos creados por error; si ya tiene ventas, desactívalo">Borrar producto</button>}
        </div>
      </div>

      {sku.tracked && (
        <div className="grid sm:grid-cols-2 gap-4 mt-6 pt-4 border-t dark:border-gray-700">
          <div>
            <p className="font-semibold text-sm mb-2">Recibir mercancía <span className="text-gray-500 font-normal">(existencia {sku.quantity}, costo {formatMXN(sku.cost_cents)})</span></p>
            <div className="flex gap-2">
              <input type="number" min={1} value={recv.qty} onChange={e => setRecv(r => ({ ...r, qty: e.target.value }))} placeholder="Cant." className={`${fieldAuto} w-20`} />
              <input inputMode="decimal" value={recv.cost} onChange={e => setRecv(r => ({ ...r, cost: e.target.value }))} placeholder="Costo c/u" className={field} />
              <button disabled={!Number(recv.qty)} onClick={receive} className={btn}>Recibir</button>
            </div>
            <label className="text-xs text-gray-500 flex items-center gap-1 mt-1"><input type="checkbox" checked={recv.withTax} onChange={e => setRecv(r => ({ ...r, withTax: e.target.checked }))} /> el costo incluye IVA (se guarda sin IVA)</label>
            <p className="text-xs text-gray-500 mt-1">El costo queda como promedio ponderado, sin IVA.</p>
          </div>
          <div>
            <p className="font-semibold text-sm mb-2">Ajustar existencia</p>
            <div className="flex gap-2">
              <input type="number" value={adj.delta} onChange={e => setAdj(a => ({ ...a, delta: e.target.value }))} placeholder="±" className={`${fieldAuto} w-20`} />
              <select value={adj.reason} onChange={e => setAdj(a => ({ ...a, reason: e.target.value }))} className={field}>
                {['adjust_count', 'adjust_damaged', 'adjust_lost', 'adjust_found', 'adjust_personal'].map(r => <option key={r} value={r}>{REASONS[r]}</option>)}
              </select>
              <button disabled={!Number(adj.delta)} onClick={adjust} className={btn}>Ajustar</button>
            </div>
            <input value={adj.note} onChange={e => setAdj(a => ({ ...a, note: e.target.value }))} placeholder="Nota (opcional)" className={`${field} mt-2`} />
          </div>
        </div>
      )}

      <p className="font-semibold text-sm mt-6 mb-2">Movimientos</p>
      <div className="max-h-56 overflow-y-auto text-sm">
        {movements.length === 0 && <p className="text-gray-500">Sin movimientos.</p>}
        {movements.map(m => (
          <div key={m.id} className="flex justify-between gap-2 py-1 border-t dark:border-gray-700">
            <span className="text-gray-500 w-36">{m.created_at ? new Date(`${m.created_at}Z`).toLocaleString('es-MX', { dateStyle: 'short', timeStyle: 'short' }) : ''}</span>
            <span className="flex-1">{REASONS[m.reason] ?? m.reason}{m.note ? ` · ${m.note}` : ''}</span>
            <span className={m.delta < 0 ? 'text-red-500' : 'text-green-600'}>{m.delta > 0 ? '+' : ''}{m.delta}</span>
            <span className="w-12 text-right text-gray-500">{m.quantity_after}</span>
          </div>
        ))}
      </div>
    </Modal>
  )
}

function LabelsDialog({ skus, onClose }: { skus: Sku[]; onClose: () => void }) {
  const [tape, setTape] = useState<'62' | '102'>(() => (localStorage.getItem('s7_label_tape') as '62' | '102') || '62')
  const [copies, setCopies] = useState(1)
  const items = skus.filter(s => s.shelf_price_cents !== null).flatMap(s => Array.from({ length: copies }, () => s))
  const print = () => { document.documentElement.dataset.printPaper = `label-${tape}`; window.print() }
  return (
    <Modal title="Etiquetas" onClose={onClose} wide>
      <div className="flex flex-wrap items-center gap-3 mb-4 text-sm">
        <select value={tape} onChange={e => { setTape(e.target.value as '62' | '102'); localStorage.setItem('s7_label_tape', e.target.value) }} className={fieldAuto}>
          <option value="62">Brother 62 mm continua</option><option value="102">Brother 102 mm continua</option>
        </select>
        <label className="flex items-center gap-2">Copias de cada una <input type="number" min={1} max={50} value={copies} onChange={e => setCopies(Math.max(1, Number(e.target.value)))} className={`${fieldAuto} w-20`} /></label>
        <button onClick={print} className={`${btn} ml-auto`}>Imprimir {items.length}</button>
      </div>
      <div className="flex flex-wrap gap-3 bg-gray-200 p-3 rounded max-h-[50vh] overflow-y-auto">
        {items.slice(0, 12).map((s, i) => <Label key={i} sku={s} tape={tape} />)}
      </div>
      <p className="text-xs text-gray-500 mt-2">En el diálogo de impresión elige la QL-1110NWB, márgenes “ninguno” y escala 100 %.</p>
      <div id="s7-print" aria-hidden className="s7-labels">{items.map((s, i) => <Label key={i} sku={s} tape={tape} />)}</div>
    </Modal>
  )
}
