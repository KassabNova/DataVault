// Stock counts (E6 task 6, R4): start a count for a scope, scan or type what's
// on the shelf, see differences, close to adjust stock. A count is saved on
// the server, so it survives reloads and another staff member can continue it.
import { useCallback, useEffect, useRef, useState } from 'react'
import { useSearchParams } from 'react-router-dom'
import { api } from '../../services/api'
import { useGames } from '../../services/games'
import { useToast } from '../../components/Toast'
import { useConfirm } from '../../components/ConfirmDialog'
import { Mascot, MascotEmpty } from '../../components/Mascot'
import { playSuccess } from '../../services/sound'
import { errorText, utc } from '../pos/util'

interface Line { sku_id: number; code: string; name: string; image_url: string | null; expected: number; counted: number; difference: number; live: number; moved_since: number; applied: number | null }
interface Count {
  id: number; name: string; status: string; scope_label: string; started_at: string | null; closed_at: string | null
  started_by_name: string | null; closed_by_name: string | null; lines: number; units: number
  summary: { lines: number; matched: number; over: number; short: number; units_over: number; units_short: number } | null
  lines_detail?: Line[]; uncounted?: { sku_id: number; code: string; name: string; quantity: number; image_url: string | null }[]
}
interface Category { id: string; name: string }

const field = 'bg-gray-50 dark:bg-gray-900 border dark:border-gray-700 rounded px-3 py-2 text-sm'
const btn = 'bg-indigo-600 hover:bg-indigo-700 text-white font-semibold rounded px-4 py-2 text-sm disabled:opacity-50'
const WHEN = new Intl.DateTimeFormat('es-MX', { dateStyle: 'short', timeStyle: 'short' })
const diffTone = (d: number) => (d === 0 ? 'text-green-400' : d > 0 ? 'text-sky-400' : 'text-red-400')

export default function StockCounts() {
  const [params, setParams] = useSearchParams()
  const id = params.get('id')
  return id ? <CountView id={Number(id)} onBack={() => setParams({})} /> : <CountList onOpen={n => setParams({ id: String(n) })} />
}

function CountList({ onOpen }: { onOpen: (id: number) => void }) {
  const toast = useToast()
  const games = useGames()
  const [rows, setRows] = useState<Count[] | null>(null)
  const [cats, setCats] = useState<Category[]>([])
  const [form, setForm] = useState({ name: '', category: '', game: '' })
  useEffect(() => {
    api.get<Count[]>('/stock-counts').then(r => setRows(r.data)).catch(() => setRows([]))
    api.get<Category[]>('/sku-categories').then(r => setCats(r.data)).catch(() => {})
  }, [])
  const start = async () => {
    try {
      const { data } = await api.post<Count>('/stock-counts', { name: form.name || `Conteo ${WHEN.format(new Date())}`,
        category: form.category || null, game: form.game || null })
      onOpen(data.id)
    } catch (e) { toast(errorText(e), 'error') }
  }
  const open = rows?.filter(r => r.status === 'open') ?? []
  return (
    <div className="p-6">
      <h1 className="text-2xl font-bold mb-4">Conteos de inventario</h1>
      <div className="bg-white dark:bg-gray-800 rounded p-4 mb-6 flex flex-wrap items-end gap-3">
        <Mascot pose="tablet" className="w-20 hidden sm:block" />
        <label className="text-xs text-gray-500">Nombre<input value={form.name} onChange={e => setForm(f => ({ ...f, name: e.target.value }))} placeholder="Ej. Refri, cajón A, sellado" className={`${field} block mt-1 w-52`} /></label>
        <label className="text-xs text-gray-500">Categoría<select value={form.category} onChange={e => setForm(f => ({ ...f, category: e.target.value }))} className={`${field} block mt-1`}>
          <option value="">Todas</option>{cats.map(c => <option key={c.id} value={c.id}>{c.name}</option>)}</select></label>
        <label className="text-xs text-gray-500">Juego<select value={form.game} onChange={e => setForm(f => ({ ...f, game: e.target.value }))} className={`${field} block mt-1`}>
          <option value="">Todos</option>{games.map(g => <option key={g.id} value={g.id}>{g.label}</option>)}</select></label>
        <button onClick={start} className={btn}>Empezar conteo</button>
        <p className="text-xs text-gray-500 basis-full">Solo cuenta lo que está en el alcance. Puedes vender mientras cuentas: lo vendido después de contar una línea no sale como faltante.</p>
      </div>
      {rows === null ? <p className="text-gray-500">Cargando…</p> : rows.length === 0 ? (
        <MascotEmpty title="Todavía no hay conteos" hint="Empieza con algo pequeño, como el refri o un cajón, para probar." />
      ) : (
        <div className="bg-white dark:bg-gray-800 rounded overflow-x-auto">
          <table className="w-full text-sm">
            <thead><tr className="text-left text-xs text-gray-500 uppercase"><th className="p-3">Conteo</th><th className="p-3">Alcance</th><th className="p-3">Inició</th>
              <th className="p-3 text-right">Líneas</th><th className="p-3">Resultado</th></tr></thead>
            <tbody>
              {[...open, ...rows.filter(r => r.status !== 'open')].map(c => (
                <tr key={c.id} onClick={() => onOpen(c.id)} className="border-t dark:border-gray-700 hover:bg-gray-50 cursor-pointer">
                  <td className="p-3 font-semibold">#{c.id} {c.name}{c.status === 'open' && <span className="ml-2 text-xs bg-green-500/20 text-green-300 rounded px-1.5">abierto</span>}</td>
                  <td className="p-3">{c.scope_label}</td>
                  <td className="p-3">{c.started_at && WHEN.format(utc(c.started_at))}<div className="text-xs text-gray-500">{c.started_by_name}</div></td>
                  <td className="p-3 text-right">{c.lines}</td>
                  <td className="p-3 text-xs">{c.status === 'cancelled' ? 'Cancelado' : c.summary
                    ? <>{c.summary.matched} bien · <span className="text-red-400">−{c.summary.units_short}</span> · <span className="text-sky-400">+{c.summary.units_over}</span></> : 'En curso'}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </div>
  )
}

function CountView({ id, onBack }: { id: number; onBack: () => void }) {
  const toast = useToast()
  const confirm = useConfirm()
  const [c, setC] = useState<Count | null>(null)
  const [scan, setScan] = useState('')
  const [zero, setZero] = useState(false)
  const [busy, setBusy] = useState(false)
  const scanRef = useRef<HTMLInputElement>(null)
  const load = useCallback(() => api.get<Count>(`/stock-counts/${id}`).then(r => setC(r.data)).catch(e => toast(errorText(e), 'error')), [id, toast])
  useEffect(() => { load() }, [load])

  const record = async (body: object) => {
    try { await api.post(`/stock-counts/${id}/lines`, body); await load() } catch (e) { toast(errorText(e), 'error') }
  }
  const onScan = async () => {
    const code = scan.trim(); if (!code) return
    setScan(''); await record({ code }); scanRef.current?.focus()
  }
  const close = async () => {
    const lines = c?.lines_detail ?? []
    const off = lines.filter(l => l.difference !== 0).length
    if (!await confirm({ title: `Cerrar conteo #${id}`, confirmText: 'Cerrar y ajustar',
      message: `Se ajustan ${off} producto(s) con diferencia${zero && c?.uncounted?.length ? ` y ${c.uncounted.length} sin contar quedan en 0` : ''}. No se puede deshacer.` })) return
    setBusy(true)
    try { const { data } = await api.post<Count>(`/stock-counts/${id}/close`, { zero_uncounted: zero }); setC(data); playSuccess() } catch (e) { toast(errorText(e), 'error') } finally { setBusy(false) }
  }
  const cancel = async () => {
    if (!await confirm({ title: 'Cancelar conteo', message: 'Se descarta el conteo; el inventario no cambia.', danger: true, confirmText: 'Cancelar conteo' })) return
    await api.post(`/stock-counts/${id}/cancel`); onBack()
  }
  if (!c) return <p className="p-6 text-gray-500">Cargando…</p>
  const open = c.status === 'open'
  const lines = c.lines_detail ?? []
  return (
    <div className="p-6">
      <div className="flex flex-wrap items-center gap-3 mb-4">
        <button onClick={onBack} className="text-sm text-indigo-400 hover:underline">← Conteos</button>
        <h1 className="text-2xl font-bold mr-auto">#{c.id} {c.name} <span className="text-base font-normal text-gray-500">· {c.scope_label}</span></h1>
        {open && <button onClick={cancel} className="text-sm text-red-400 hover:underline">Cancelar conteo</button>}
      </div>
      {c.status === 'closed' && c.summary && (
        <div className="bg-white dark:bg-gray-800 rounded p-4 mb-4 flex items-center gap-4">
          <Mascot pose="thumbsup" className="w-24" />
          <div>
            <p className="font-semibold text-lg">Conteo cerrado</p>
            <p className="text-sm text-gray-400">{c.summary.matched} de {c.summary.lines} cuadraron · faltaron {c.summary.units_short} piezas · sobraron {c.summary.units_over}.
              {c.closed_by_name && ` Cerró ${c.closed_by_name}.`} Los ajustes quedan en el historial de cada producto como “Conteo #{c.id}”.</p>
          </div>
        </div>
      )}
      {open && (
        <div className="flex gap-2 mb-4">
          <input ref={scanRef} autoFocus value={scan} onChange={e => setScan(e.target.value)} onKeyDown={e => e.key === 'Enter' && onScan()}
                 placeholder="Escanea el código de barras o escribe el código SKU (cada escaneo suma 1)" className={`${field} flex-1 py-3`} />
          <button onClick={onScan} className={btn}>Sumar</button>
        </div>
      )}
      <div className="grid xl:grid-cols-[1fr_320px] gap-4 items-start">
        <div className="bg-white dark:bg-gray-800 rounded overflow-x-auto">
          <table className="w-full text-sm">
            <thead><tr className="text-left text-xs text-gray-500 uppercase"><th className="p-2">Producto</th><th className="p-2 text-right">Sistema</th>
              <th className="p-2 text-right">Contado</th><th className="p-2 text-right">Diferencia</th>{open && <th className="p-2"></th>}</tr></thead>
            <tbody>
              {lines.map(l => (
                <tr key={l.sku_id} className="border-t dark:border-gray-700">
                  <td className="p-2"><div className="flex items-center gap-2">{l.image_url && <img src={l.image_url} alt="" className="w-7 rounded" />}
                    <div><div>{l.name}</div><div className="text-xs text-gray-500">{l.code}{open && l.moved_since !== 0 && ` · ${l.moved_since > 0 ? '+' : ''}${l.moved_since} desde que se contó`}</div></div></div></td>
                  <td className="p-2 text-right">{l.expected}</td>
                  <td className="p-2 text-right">{open ? <CountInput key={`${l.sku_id}-${l.counted}`} value={l.counted} onSave={n => record({ sku_id: l.sku_id, counted: n })} /> : l.counted}</td>
                  <td className={`p-2 text-right font-semibold ${diffTone(l.difference)}`}>{l.difference > 0 ? '+' : ''}{l.difference}</td>
                  {open && <td className="p-2"><button onClick={async () => { await api.delete(`/stock-counts/${id}/lines/${l.sku_id}`); load() }} className="text-gray-400 hover:text-red-400" aria-label="Quitar">✕</button></td>}
                </tr>
              ))}
              {lines.length === 0 && <tr><td colSpan={5}><MascotEmpty title="Empieza a escanear" hint="Cada escaneo suma una pieza. También puedes escribir la cantidad en un producto de la lista de la derecha." /></td></tr>}
            </tbody>
          </table>
        </div>
        {open && (
          <aside className="bg-white dark:bg-gray-800 rounded p-4 space-y-3 xl:sticky xl:top-4">
            <h3 className="text-xs font-semibold text-gray-500 uppercase">Sin contar ({c.uncounted?.length ?? 0})</h3>
            <div className="max-h-96 overflow-y-auto divide-y dark:divide-gray-700 text-sm">
              {c.uncounted?.map(u => (
                <div key={u.sku_id} className="flex items-center gap-2 py-1.5">
                  <span className="flex-1">{u.name}<span className="text-xs text-gray-500"> · sistema {u.quantity}</span></span>
                  <CountInput value={null} onSave={n => record({ sku_id: u.sku_id, counted: n })} />
                </div>
              ))}
              {!c.uncounted?.length && <p className="text-gray-500 py-2">Todo lo del alcance está contado.</p>}
            </div>
            <label className="flex items-start gap-2 text-sm"><input type="checkbox" checked={zero} onChange={e => setZero(e.target.checked)} className="mt-1" />
              <span>Lo que no se contó no está en la tienda: dejarlo en 0. Si no lo marcas, queda como está.</span></label>
            <button disabled={busy || (!lines.length && !zero)} onClick={close} className={`${btn} w-full py-3`}>Cerrar y ajustar inventario</button>
          </aside>
        )}
      </div>
    </div>
  )
}

function CountInput({ value, onSave }: { value: number | null; onSave: (n: number) => void }) {
  const [v, setV] = useState(value === null ? '' : String(value))
  const commit = () => { const n = parseInt(v, 10); if (Number.isInteger(n) && n >= 0 && n !== value) onSave(n) }
  return <input value={v} onChange={e => setV(e.target.value)} onBlur={commit} onKeyDown={e => e.key === 'Enter' && commit()} inputMode="numeric"
                placeholder="#" className={`${field} w-16 text-right py-1`} />
}
