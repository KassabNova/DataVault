import { useEffect, useState } from 'react'
import { api } from '../services/api'
import { useToast } from '../components/Toast'
import JobsPanel from '../components/JobsPanel'
import GamesPanel from '../components/GamesPanel'
import TaxPanel from '../components/TaxPanel'
import ExclusionsPanel from '../components/ExclusionsPanel'
import MarkupPanel from '../components/MarkupPanel'
import ExchangeRatePanel from '../components/ExchangeRatePanel'

interface SettingRow {
  key: string; kind: string; group: string; label: string; description: string
  value: any; default: any; overridden: boolean; min: string | null; max: string | null
  choices: string[]; updated_at: string | null; updated_by: string | null
}

const GROUP_TITLES: Record<string, string> = { loyalty: 'Lealtad: puntos y crédito', backup: 'Respaldos', pricing: 'Precios', buylist: 'Compras / trade-in', receipt: 'Ticket', ludoteca: 'Ludoteca', locations: 'Ubicaciones: cajones, pilas y carpetas', store: 'Tienda online · Visítanos', general: 'General' }

function formatWhen(iso: string | null) {
  if (!iso) return 'nunca'
  return new Date(iso.endsWith('Z') ? iso : `${iso}Z`).toLocaleString()
}

function SettingEditor({ s, onSaved }: { s: SettingRow; onSaved: (r: SettingRow) => void }) {
  const toast = useToast()
  const [draft, setDraft] = useState(String(s.value))
  const [saving, setSaving] = useState(false)
  useEffect(() => setDraft(String(s.value)), [s.value])

  const save = async () => {
    setSaving(true)
    try {
      const { data } = await api.patch(`/admin/settings/${s.key}`, { value: draft })
      onSaved(data)
      toast('Guardado')
    } catch (err: any) {
      toast(err?.response?.data?.detail || 'No se pudo guardar', 'error')
    }
    setSaving(false)
  }

  const dirty = draft !== String(s.value)
  return (
    <div className="border dark:border-gray-700 rounded p-4 bg-white dark:bg-gray-800">
      <div className="flex items-start justify-between gap-4 flex-wrap">
        <div className="min-w-0">
          <div className="font-medium">{s.label}</div>
          {s.description && <div className="text-xs text-gray-500 mt-0.5">{s.description}</div>}
          <div className="text-[11px] text-gray-400 mt-1">
            Último cambio: {formatWhen(s.updated_at)}{s.updated_by ? ` · ${s.updated_by}` : ''}
            {!s.overridden && ` · valor por defecto (${s.default})`}
          </div>
        </div>
        <div className="flex items-center gap-2">
          {s.kind === 'choice' ? (
            <select value={draft} onChange={e => setDraft(e.target.value)}
              className="border dark:border-gray-700 dark:bg-gray-900 rounded px-2 py-1.5 text-sm">
              {s.choices.map(c => <option key={c} value={c}>{c}</option>)}
            </select>
          ) : (
            <input value={draft} onChange={e => setDraft(e.target.value)} inputMode="decimal"
              onKeyDown={e => { if (e.key === 'Enter' && dirty) save() }}
              className="border dark:border-gray-700 dark:bg-gray-900 rounded px-2 py-1.5 text-sm w-28 text-right" />
          )}
          <button onClick={save} disabled={!dirty || saving}
            className="bg-indigo-600 text-white px-3 py-1.5 rounded text-sm disabled:opacity-40">
            {saving ? '...' : 'Guardar'}
          </button>
        </div>
      </div>
      {(s.min || s.max) && <div className="text-[10px] text-gray-400 mt-2">Rango: {s.min ?? '—'} a {s.max ?? '—'}</div>}
    </div>
  )
}

export default function Settings() {
  const [rows, setRows] = useState<SettingRow[] | null>(null)
  useEffect(() => { api.get('/admin/settings').then(r => setRows(r.data)).catch(() => setRows([])) }, [])

  if (rows === null) return <div className="p-6 text-gray-400">Cargando...</div>
  const groups = [...new Set(rows.map(r => r.group))].sort((a, b) => (a === 'pricing' ? -1 : b === 'pricing' ? 1 : 0))
  const replace = (r: SettingRow) => setRows(rs => rs!.map(x => (x.key === r.key ? r : x)))

  return (
    <div className="p-6 max-w-6xl">
      <h1 className="text-2xl font-bold mb-4">Configuración</h1>
      <section className="mb-6">
        <h2 className="text-sm font-semibold text-gray-500 uppercase mb-2">Impuestos</h2>
        <TaxPanel />
      </section>
      {groups.map(g => (
        <section key={g} className="mb-6">
          <h2 className="text-sm font-semibold text-gray-500 uppercase mb-2">{GROUP_TITLES[g] ?? g}</h2>
          <div className="space-y-2">
            {rows.filter(r => r.group === g).map(s => s.key === 'usd_to_mxn'
              ? <ExchangeRatePanel key={s.key} value={s.value} updatedAt={s.updated_at} updatedBy={s.updated_by} onSaved={replace} />
              : <SettingEditor key={s.key} s={s} onSaved={replace} />)}
            {g === 'buylist' && <ExclusionsPanel />}
            {g === 'pricing' && <><h3 className="text-xs font-semibold text-gray-500 uppercase pt-2">Márgenes por juego y categoría</h3><MarkupPanel /></>}
          </div>
        </section>
      ))}
      <section className="mb-6">
        <h2 className="text-sm font-semibold text-gray-500 uppercase mb-2">Juegos</h2>
        <p className="text-xs text-gray-500 mb-2">Los juegos activos aparecen en catálogo, tienda, POS y escáner, y se sincronizan con TCGCSV cada día a las 21:00 UTC. Desactivar un juego no borra sus datos.</p>
        <GamesPanel />
      </section>
      <section className="mb-6">
        <h2 className="text-sm font-semibold text-gray-500 uppercase mb-2">Tareas programadas</h2>
        <JobsPanel />
      </section>
    </div>
  )
}
