// Exchange rate (E4 R5.3): set by hand. Shows the current rate, who changed it, its history, and what a
// new rate would do to suggested prices and binder levels before saving.
import { useEffect, useState } from 'react'
import { api } from '../services/api'
import { useToast } from './Toast'

interface Impact { old_rate: string; new_rate: string; change_pct: number; priced_skus: number; flagged_now: number; flagged_after: number; binder_level_changes: number; example_10_usd_mxn_cents: number }
interface Change { at: string | null; by: string; old: string | null; new: string }
const when = (iso: string | null) => iso ? new Date(iso.endsWith('Z') ? iso : `${iso}Z`).toLocaleString('es-MX', { dateStyle: 'medium', timeStyle: 'short' }) : '—'
const mxn = (c: number) => `$${(c / 100).toLocaleString('es-MX', { minimumFractionDigits: 2 })}`

export default function ExchangeRatePanel({ value, updatedAt, updatedBy, onSaved }: { value: string; updatedAt: string | null; updatedBy: string | null; onSaved: (row: any) => void }) {
  const toast = useToast()
  const [draft, setDraft] = useState(String(value))
  const [impact, setImpact] = useState<Impact | null>(null)
  const [history, setHistory] = useState<Change[]>([])
  const [busy, setBusy] = useState(false)
  const loadHistory = () => api.get<Change[]>('/admin/settings/usd_to_mxn/history').then(r => setHistory(r.data)).catch(() => {})
  useEffect(() => { loadHistory() }, [])
  useEffect(() => { setDraft(String(value)); setImpact(null) }, [value])
  const n = Number(draft.replace(',', '.'))
  const valid = Number.isFinite(n) && n >= 1 && n <= 100
  const dirty = valid && Math.abs(n - Number(value)) > 0.0001

  const preview = async () => {
    setBusy(true)
    try { setImpact((await api.get<Impact>('/admin/settings/usd_to_mxn/impact', { params: { rate: n } })).data) } catch { toast('No se pudo calcular', 'error') }
    setBusy(false)
  }
  const save = async () => {
    setBusy(true)
    try {
      const { data } = await api.patch('/admin/settings/usd_to_mxn', { value: n.toFixed(2) })
      onSaved(data); loadHistory(); setImpact(null)
      api.post('/jobs/price_check/run').catch(() => {})   // refresh the Sugerido flags and the Dashboard card
      toast(`Tipo de cambio: ${n.toFixed(2)}. Recalculando sugeridos…`)
    } catch (e: any) { toast(e?.response?.data?.detail || 'No se pudo guardar', 'error') }
    setBusy(false)
  }

  return (
    <div className="border dark:border-gray-700 rounded p-4 bg-white dark:bg-gray-800 space-y-3">
      <div className="flex flex-wrap items-end gap-4">
        <div className="mr-auto">
          <div className="font-medium">Tipo de cambio</div>
          <div className="text-3xl font-bold">{Number(value).toFixed(2)} <span className="text-sm font-normal text-gray-500">MXN por USD</span></div>
          <div className="text-[11px] text-gray-400">Último cambio: {when(updatedAt)}{updatedBy ? ` · ${updatedBy}` : ''} · se actualiza a mano</div>
        </div>
        <label className="text-sm">Nuevo
          <input value={draft} onChange={e => { setDraft(e.target.value); setImpact(null) }} inputMode="decimal"
            onKeyDown={e => { if (e.key === 'Enter' && dirty) preview() }}
            className="block border dark:border-gray-700 dark:bg-gray-900 rounded px-2 py-1.5 w-28 text-right" /></label>
        <button onClick={preview} disabled={!dirty || busy} className="border dark:border-gray-600 px-3 py-1.5 rounded text-sm disabled:opacity-40">Ver efecto</button>
        <button onClick={save} disabled={!dirty || busy || !impact} title={!impact ? 'Primero «Ver efecto»' : ''}
          className="bg-indigo-600 text-white px-3 py-1.5 rounded text-sm disabled:opacity-40">Guardar</button>
      </div>
      {!valid && <p className="text-xs text-red-500">Escribe un número entre 1 y 100.</p>}
      {impact && (
        <div className={`rounded p-3 text-sm ${Math.abs(impact.change_pct) >= 10 ? 'bg-amber-500/10 border border-amber-500/40' : 'bg-gray-100 dark:bg-gray-900'}`}>
          <p><b>{impact.change_pct > 0 ? '+' : ''}{impact.change_pct} %</b> ({impact.old_rate} → {Number(impact.new_rate).toFixed(2)}). Una carta de US$10 pasaría a {mxn(impact.example_10_usd_mxn_cents)} de mercado.</p>
          <ul className="list-disc ml-5 text-xs text-gray-500 mt-1">
            <li>Productos con precio sugerido fuera del margen de alerta: {impact.flagged_now} → <b>{impact.flagged_after}</b> (de {impact.priced_skus} con precio de mercado).</li>
            <li>Cartas que cambiarían de nivel de carpeta: <b>{impact.binder_level_changes}</b>.</li>
            <li>Los precios en anaquel no cambian solos: revisa la columna «Sugerido» en Productos.</li>
          </ul>
          {Math.abs(impact.change_pct) >= 10 && <p className="text-xs text-amber-600 mt-1">Es un cambio grande; confirma que el número es correcto antes de guardar.</p>}
        </div>
      )}
      {history.length > 0 && (
        <details className="text-xs"><summary className="cursor-pointer text-gray-500">Historial ({history.length})</summary>
          <table className="mt-2 w-full max-w-md"><tbody>{history.map((h, i) => (
            <tr key={i} className="border-t dark:border-gray-700"><td className="py-1">{when(h.at)}</td><td>{h.old ?? '—'} → <b>{h.new}</b></td><td className="text-gray-500">{h.by}</td></tr>))}</tbody></table>
        </details>
      )}
    </div>
  )
}
