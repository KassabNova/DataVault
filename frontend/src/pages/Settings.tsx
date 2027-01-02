import { useSearchParams } from 'react-router-dom'
import { useEffect, useState } from 'react'
import { api } from '../services/api'
import { useToast } from '../components/Toast'
import JobsPanel from '../components/JobsPanel'
import GamesPanel from '../components/GamesPanel'
import TaxPanel from '../components/TaxPanel'
import ExclusionsPanel from '../components/ExclusionsPanel'
import MarkupPanel from '../components/MarkupPanel'
import ExchangeRatePanel from '../components/ExchangeRatePanel'
import ConditionPhotos from '../components/ConditionPhotos'
import MenuSetsPanel from '../components/MenuSetsPanel'

interface SettingRow {
  key: string; kind: string; group: string; label: string; description: string
  value: any; default: any; overridden: boolean; min: string | null; max: string | null
  choices: string[]; updated_at: string | null; updated_by: string | null
}

const GROUP_TITLES: Record<string, string> = { images: 'Imágenes (espejo local)', loyalty: 'Lealtad: puntos y crédito', backup: 'Respaldos', pricing: 'Precios', buylist: 'Compras / trade-in', receipt: 'Ticket', ludoteca: 'Ludoteca', locations: 'Ubicaciones: cajones, pilas y carpetas', store: 'Tienda online · Visítanos', conditions: 'Condiciones de las cartas', payments: 'Pagos en línea (Mercado Pago)', general: 'General' }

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
          ) : s.kind === 'str' && String(s.default ?? '').length > 60 ? (
            <textarea value={draft} onChange={e => setDraft(e.target.value)} rows={5}
              className="border dark:border-gray-700 dark:bg-gray-900 rounded px-2 py-1.5 text-sm w-[min(36rem,80vw)]" />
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

const SPECIAL: { id: string; title: string }[] = [
  { id: 'taxes', title: 'Impuestos' }, { id: 'games', title: 'Juegos' }, { id: 'menu', title: 'Menú TCG: sets nuevos' }, { id: 'jobs', title: 'Tareas programadas' },
]
const ORDER = ['store', 'pricing', 'taxes', 'buylist', 'conditions', 'loyalty', 'receipt', 'ludoteca', 'locations', 'games', 'menu', 'jobs', 'backup', 'general']

/** Configuración: a side menu of sections (one shown at a time) and a search across every setting. */
export default function Settings() {
  const [rows, setRows] = useState<SettingRow[] | null>(null)
  const [params, setParams] = useSearchParams()
  const [q, setQ] = useState('')
  useEffect(() => { api.get('/admin/settings').then(r => setRows(r.data)).catch(() => setRows([])) }, [])

  if (rows === null) return <div className="p-6 text-gray-400">Cargando...</div>
  const replace = (r: SettingRow) => setRows(rs => rs!.map(x => (x.key === r.key ? r : x)))
  const groups = [...new Set(rows.map(r => r.group))].filter(g => g !== 'menu_internal')
  const sections = [...groups.map(g => ({ id: g, title: GROUP_TITLES[g] ?? g })), ...SPECIAL]
    .sort((a, b) => (ORDER.indexOf(a.id) + 1 || 99) - (ORDER.indexOf(b.id) + 1 || 99))
  const current = sections.some(x => x.id === params.get('s')) ? params.get('s')! : sections[0]?.id
  const needle = q.trim().toLowerCase()
  const hits = needle ? rows.filter(r => r.group !== 'menu_internal' && `${r.label} ${r.description} ${r.key} ${GROUP_TITLES[r.group] ?? ''}`.toLowerCase().includes(needle)) : []
  const count = (id: string) => rows.filter(r => r.group === id).length
  const editor = (st: SettingRow) => st.key === 'usd_to_mxn'
    ? <ExchangeRatePanel key={st.key} value={st.value} updatedAt={st.updated_at} updatedBy={st.updated_by} onSaved={replace} />
    : <SettingEditor key={st.key} s={st} onSaved={replace} />

  return (
    <div className="p-6 max-w-6xl">
      <h1 className="text-2xl font-bold mb-4">Configuración</h1>
      <div className="grid md:grid-cols-[220px_1fr] gap-6">
        <nav className="md:sticky md:top-4 self-start space-y-1">
          <input value={q} onChange={e => setQ(e.target.value)} placeholder="Buscar ajuste…" aria-label="Buscar ajuste"
            className="w-full border dark:border-gray-700 dark:bg-gray-800 rounded px-3 py-2 text-sm mb-2" />
          {sections.map(x => (
            <button key={x.id} onClick={() => { setQ(''); setParams({ s: x.id }, { replace: true }) }}
              className={`w-full text-left px-3 py-2 rounded text-sm flex justify-between gap-2 ${!needle && current === x.id ? 'bg-indigo-600 text-white' : 'hover:bg-gray-100 dark:hover:bg-gray-800'}`}>
              <span>{x.title}</span>{count(x.id) > 0 && <span className="text-xs opacity-60">{count(x.id)}</span>}
            </button>
          ))}
        </nav>
        <div className="min-w-0">
          {needle ? (
            <section>
              <h2 className="text-sm font-semibold text-gray-500 uppercase mb-2">{hits.length} {hits.length === 1 ? 'resultado' : 'resultados'} para «{q}»</h2>
              <div className="space-y-2">{hits.map(st => (
                <div key={st.key}><p className="text-xs text-gray-500 mb-1">{GROUP_TITLES[st.group] ?? st.group}</p>{editor(st)}</div>
              ))}</div>
              {hits.length === 0 && <p className="text-sm text-gray-500">Nada coincide. Prueba otra palabra (p. ej. «puntos», «redondeo», «cajón»).</p>}
            </section>
          ) : (
            <section>
              <h2 className="text-sm font-semibold text-gray-500 uppercase mb-2">{sections.find(x => x.id === current)?.title}</h2>
              {current === 'taxes' ? <TaxPanel /> : current === 'games' ? (
                <><p className="text-xs text-gray-500 mb-2">Los juegos activos aparecen en catálogo, tienda, POS y escáner, y se sincronizan con TCGCSV cada día a las 21:00 UTC. Desactivar un juego no borra sus datos.</p><GamesPanel /></>
              ) : current === 'jobs' ? <JobsPanel /> : current === 'menu' ? <MenuSetsPanel /> : (
                <div className="space-y-2">
                  {current === 'conditions' && <ConditionPhotos />}
                  {rows.filter(r => r.group === current && !r.key.endsWith('_photo')).map(editor)}
                  {current === 'buylist' && <ExclusionsPanel />}
                  {current === 'pricing' && <><h3 className="text-xs font-semibold text-gray-500 uppercase pt-2">Márgenes por juego y categoría</h3><MarkupPanel /></>}
                </div>
              )}
            </section>
          )}
        </div>
      </div>
    </div>
  )
}
