// Activity log (E6 task 9, R8): who changed what and when. Owner only.
import { useEffect, useState } from 'react'
import { api } from '../../services/api'
import { MascotEmpty } from '../../components/Mascot'
import { errorText, utc } from '../pos/util'

interface Entry { id: number; entity_type: string; entity_id: number; action: string; changes: unknown; user: string; staff_name: string | null; ip: string | null; created_at: string | null }
interface Page { total: number; items: Entry[]; entities: string[]; staff: { id: number; name: string }[] }

const ENTITY: Record<string, string> = {
  sku: 'Producto', sale: 'Venta', shift: 'Caja', order: 'Pedido', trade_in: 'Compra', stock_count: 'Conteo', import_batch: 'Importación',
  setting: 'Configuración', tax_category: 'Impuesto', sku_category: 'Categoría', buylist_exclusion: 'No compramos', staff_user: 'Usuario',
  game: 'Juego', pricing_rule: 'Regla de precio', inventory_item: 'Inventario (prueba)', product: 'Producto (prueba)',
}
const ACTION: Record<string, string> = {
  create: 'creó', update: 'cambió', delete: 'borró', receive: 'recibió', adjust: 'ajustó', void: 'anuló', return: 'devolvió', open: 'abrió',
  close: 'cerró', cash_movement: 'movimiento de caja', status: 'cambió estado', pickup: 'entregó', accept: 'pagó', cancel: 'canceló',
  start: 'empezó', confirm: 'confirmó', reprice: 'actualizó precios', remove: 'quitó', login: 'inició sesión', logout: 'cerró sesión',
}
const field = 'bg-gray-50 dark:bg-gray-900 border dark:border-gray-700 rounded px-3 py-2 text-sm'
const WHEN = new Intl.DateTimeFormat('es-MX', { dateStyle: 'short', timeStyle: 'medium' })
const PER = 50

function Changes({ value }: { value: unknown }) {
  if (value === null || value === undefined) return null
  if (typeof value !== 'object') return <span className="text-gray-500">{String(value)}</span>
  return (
    <span className="text-xs text-gray-500">
      {Object.entries(value as Record<string, unknown>).map(([k, v]) => (
        <span key={k} className="mr-3"><span className="text-gray-400">{k}</span> {typeof v === 'object' ? JSON.stringify(v) : String(v)}</span>
      ))}
    </span>
  )
}

export default function ActivityLog() {
  const [f, setF] = useState({ staff_id: '', entity: '', start: '', end: '', q: '' })
  const [page, setPage] = useState(1)
  const [data, setData] = useState<Page | null>(null)
  const [error, setError] = useState<string | null>(null)
  useEffect(() => {
    const t = setTimeout(() => {
      const params = Object.fromEntries(Object.entries({ ...f, page, per_page: PER }).filter(([, v]) => v !== ''))
      api.get<Page>('/admin/audit-log', { params }).then(r => { setData(r.data); setError(null) }).catch(e => setError(errorText(e)))
    }, 250)
    return () => clearTimeout(t)
  }, [f, page])
  const set = (patch: Partial<typeof f>) => { setF(x => ({ ...x, ...patch })); setPage(1) }
  const pages = data ? Math.max(1, Math.ceil(data.total / PER)) : 1

  return (
    <div className="p-6">
      <h1 className="text-2xl font-bold mb-4">Actividad</h1>
      <div className="flex flex-wrap gap-2 mb-4">
        <select value={f.staff_id} onChange={e => set({ staff_id: e.target.value })} className={field}>
          <option value="">Todo el personal</option>{data?.staff.map(s => <option key={s.id} value={s.id}>{s.name}</option>)}
        </select>
        <select value={f.entity} onChange={e => set({ entity: e.target.value })} className={field}>
          <option value="">Todo</option>{data?.entities.map(e => <option key={e} value={e}>{ENTITY[e] ?? e}</option>)}
        </select>
        <input type="date" value={f.start} onChange={e => set({ start: e.target.value })} className={field} />
        <span className="self-center text-gray-500">a</span>
        <input type="date" value={f.end} onChange={e => set({ end: e.target.value })} className={field} />
        <input value={f.q} onChange={e => set({ q: e.target.value })} placeholder="Buscar (número, correo, texto)" className={`${field} w-56`} />
        {data && <span className="self-center text-sm text-gray-500 ml-auto">{data.total} registros</span>}
      </div>
      {error && <p className="text-red-400 text-sm mb-3">{error}</p>}
      <div className="bg-white dark:bg-gray-800 rounded overflow-x-auto">
        <table className="w-full text-sm">
          <thead><tr className="text-left text-xs text-gray-500 uppercase"><th className="p-3">Cuándo</th><th className="p-3">Quién</th><th className="p-3">Qué</th><th className="p-3">Detalle</th></tr></thead>
          <tbody>
            {data?.items.map(r => (
              <tr key={r.id} className="border-t dark:border-gray-700 align-top">
                <td className="p-3 whitespace-nowrap">{r.created_at && WHEN.format(utc(r.created_at))}</td>
                <td className="p-3">{r.staff_name ?? r.user}{r.ip && <div className="text-xs text-gray-500">{r.ip}</div>}</td>
                <td className="p-3 whitespace-nowrap">{ACTION[r.action] ?? r.action} · {ENTITY[r.entity_type] ?? r.entity_type}{r.entity_id ? ` #${r.entity_id}` : ''}</td>
                <td className="p-3"><Changes value={r.changes} /></td>
              </tr>
            ))}
            {data && data.items.length === 0 && <tr><td colSpan={4}><MascotEmpty title="Nada con esos filtros" /></td></tr>}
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
    </div>
  )
}
