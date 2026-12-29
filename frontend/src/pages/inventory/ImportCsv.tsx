// CSV inventory import (E6 task 5, R3): upload, check every row against the
// catalog, pick the right card where there's doubt, then add it all at once.
import { useEffect, useState } from 'react'
import { api } from '../../services/api'
import { useToast } from '../../components/Toast'
import { Mascot, MascotEmpty } from '../../components/Mascot'
import { playSuccess } from '../../services/sound'
import { errorText, utc } from '../pos/util'

interface CardRef { id: string; name: string; set_id: string; number: string; rarity: string | null; image_url: string | null }
interface Row {
  line: number; kind: 'card' | 'sku'; status: 'matched' | 'ambiguous' | 'unmatched' | 'error' | 'skipped' | 'imported'
  error: string | null; quantity: number; name?: string; set?: string; set_name?: string; number?: string; code?: string
  condition?: string; language?: string; finish?: string; card_id?: string; match?: CardRef & { code?: string }; candidates?: CardRef[] | null
}
interface Batch { id: number; filename: string; format_label: string; status: string; created_at: string | null
  counts: Record<string, number>; summary: { imported_rows: number; units: number; skus: number; skipped_rows: number } | null; rows: Row[] }

const STATUS: Record<string, { label: string; tone: string }> = {
  matched: { label: 'Lista', tone: 'text-green-400' }, ambiguous: { label: 'Elige', tone: 'text-amber-400' },
  unmatched: { label: 'Sin coincidencia', tone: 'text-red-400' }, error: { label: 'Error', tone: 'text-red-400' },
  skipped: { label: 'Omitida', tone: 'text-gray-500' }, imported: { label: 'Importada', tone: 'text-green-400' },
}
const FILTERS = [['', 'Todas'], ['ambiguous', 'Por elegir'], ['unmatched', 'Sin coincidencia'], ['error', 'Errores'], ['matched', 'Listas']] as const
const btn = 'bg-indigo-600 hover:bg-indigo-700 text-white font-semibold rounded px-4 py-2 text-sm disabled:opacity-50'
const WHEN = new Intl.DateTimeFormat('es-MX', { dateStyle: 'short', timeStyle: 'short' })
const setCode = (id: string) => id.split(':')[1]?.toUpperCase()

export default function ImportCsv() {
  const toast = useToast()
  const [batch, setBatch] = useState<Batch | null>(null)
  const [past, setPast] = useState<Batch[]>([])
  const [filter, setFilter] = useState('')
  const [busy, setBusy] = useState(false)
  useEffect(() => { api.get<Batch[]>('/imports').then(r => setPast(r.data)).catch(() => {}) }, [batch?.status])

  const upload = async (file: File) => {
    setBusy(true)
    try {
      const form = new FormData(); form.append('file', file)
      const { data } = await api.post<Batch>('/imports', form)
      setBatch(data); setFilter(data.counts.ambiguous ? 'ambiguous' : '')
    } catch (e) { toast(errorText(e), 'error') } finally { setBusy(false) }
  }
  const fix = async (line: number, body: object) => {
    if (!batch) return
    try { setBatch((await api.patch<Batch>(`/imports/${batch.id}/rows/${line}`, body)).data) } catch (e) { toast(errorText(e), 'error') }
  }
  const confirm = async () => {
    if (!batch) return
    setBusy(true)
    try { setBatch((await api.post<Batch>(`/imports/${batch.id}/confirm`)).data); playSuccess() } catch (e) { toast(errorText(e), 'error') } finally { setBusy(false) }
  }
  const open = async (id: number) => setBatch((await api.get<Batch>(`/imports/${id}`)).data)

  if (!batch) {
    return (
      <div className="p-6 max-w-4xl">
        <h1 className="text-2xl font-bold mb-4">Importar inventario</h1>
        <label className={`flex flex-col sm:flex-row items-center gap-6 border-2 border-dashed dark:border-gray-700 rounded-lg p-8 cursor-pointer hover:border-indigo-500 ${busy ? 'opacity-50' : ''}`}
               onDragOver={e => e.preventDefault()} onDrop={e => { e.preventDefault(); const f = e.dataTransfer.files[0]; if (f) upload(f) }}>
          <Mascot pose="tablet" className="w-32" />
          <div>
            <p className="font-semibold text-lg">{busy ? 'Revisando el archivo…' : 'Suelta aquí un CSV o haz clic para elegirlo'}</p>
            <p className="text-sm text-gray-500 mt-1">Reconocemos exportaciones de ManaBox, TCGplayer, Moxfield y Delver Lens, y las plantillas de la tienda. Nada cambia hasta que confirmes.</p>
            <p className="text-sm mt-2">Plantillas: <a href="/api/v1/imports/templates/cartas.csv" onClick={e => e.stopPropagation()} className="text-indigo-400 hover:underline">cartas</a> ·{' '}
              <a href="/api/v1/imports/templates/producto.csv" onClick={e => e.stopPropagation()} className="text-indigo-400 hover:underline">producto sellado y otros (por código de barras)</a></p>
            <p className="text-xs text-gray-500 mt-2">Los precios de compra de apps como ManaBox vienen en dólares, así que no se usan; las cartas nuevas toman el precio sugerido.</p>
          </div>
          <input type="file" accept=".csv,text/csv" className="hidden" disabled={busy} onChange={e => { const f = e.target.files?.[0]; if (f) upload(f); e.target.value = '' }} />
        </label>
        {past.length > 0 && (
          <div className="mt-6">
            <h2 className="text-xs font-semibold text-gray-500 uppercase mb-2">Importaciones anteriores</h2>
            <div className="bg-white dark:bg-gray-800 rounded divide-y dark:divide-gray-700 text-sm">
              {past.map(b => (
                <button key={b.id} onClick={() => open(b.id)} className="w-full text-left flex gap-3 px-3 py-2 hover:bg-gray-50">
                  <span className="font-semibold">#{b.id}</span><span className="flex-1">{b.filename} <span className="text-gray-500">· {b.format_label}</span></span>
                  <span className="text-gray-500">{b.created_at && WHEN.format(utc(b.created_at))}</span>
                  <span>{b.status === 'confirmed' ? `${b.summary?.units} piezas` : b.status === 'cancelled' ? 'Cancelada' : 'Sin confirmar'}</span>
                </button>
              ))}
            </div>
          </div>
        )}
      </div>
    )
  }

  const done = batch.status === 'confirmed'
  const rows = batch.rows.filter(r => !filter || r.status === filter)
  const ready = batch.counts.matched ?? 0
  return (
    <div className="p-6">
      <div className="flex flex-wrap items-center gap-3 mb-4">
        <button onClick={() => setBatch(null)} className="text-sm text-indigo-400 hover:underline">← Importar otro</button>
        <h1 className="text-2xl font-bold mr-auto">{batch.filename} <span className="text-base font-normal text-gray-500">· {batch.format_label}</span></h1>
        {batch.status === 'preview' && <button onClick={async () => { await api.post(`/imports/${batch.id}/cancel`); setBatch(null) }} className="text-sm text-red-400 hover:underline">Descartar</button>}
      </div>
      {done && batch.summary ? (
        <div className="bg-white dark:bg-gray-800 rounded p-4 mb-4 flex items-center gap-4">
          <Mascot pose="thumbsup" className="w-24" />
          <div>
            <p className="font-semibold text-lg">Listo: {batch.summary.units} piezas en {batch.summary.skus} productos</p>
            <p className="text-sm text-gray-400">{batch.summary.imported_rows} filas importadas{batch.summary.skipped_rows > 0 && `, ${batch.summary.skipped_rows} se quedaron fuera`}. Revisa los precios en Cartas sueltas.</p>
            {batch.summary.skipped_rows > 0 && <a href={`/api/v1/imports/${batch.id}/skipped.csv`} className="text-sm text-indigo-400 hover:underline">Descargar las filas que no entraron</a>}
          </div>
        </div>
      ) : (
        <div className="flex flex-wrap items-center gap-3 mb-4 text-sm">
          <span><b className="text-green-400">{ready}</b> listas ({batch.counts.units} piezas)</span>
          {!!batch.counts.ambiguous && <span><b className="text-amber-400">{batch.counts.ambiguous}</b> por elegir</span>}
          {!!(batch.counts.unmatched || batch.counts.error) && <span><b className="text-red-400">{(batch.counts.unmatched ?? 0) + (batch.counts.error ?? 0)}</b> no entran</span>}
          <button disabled={busy || !ready} onClick={confirm} className={`${btn} ml-auto`}>Agregar {ready} filas al inventario</button>
        </div>
      )}
      <div className="flex gap-1 mb-2">
        {FILTERS.map(([k, label]) => (
          <button key={k} onClick={() => setFilter(k)} className={`px-3 py-1 rounded text-sm ${filter === k ? 'bg-indigo-600 text-white' : 'border dark:border-gray-700'}`}>{label}</button>
        ))}
      </div>
      <div className="bg-white dark:bg-gray-800 rounded overflow-x-auto">
        <table className="w-full text-sm">
          <thead><tr className="text-left text-xs text-gray-500 uppercase"><th className="p-2">Línea</th><th className="p-2">En el archivo</th>
            <th className="p-2">Carta / producto</th><th className="p-2 text-right">Cant.</th><th className="p-2">Estado</th></tr></thead>
          <tbody>
            {rows.map(r => (
              <tr key={r.line} className="border-t dark:border-gray-700 align-top">
                <td className="p-2 text-gray-500">{r.line}</td>
                <td className="p-2">{r.kind === 'sku' ? r.code : <>{r.name || '—'} <span className="text-xs text-gray-500">{r.set || r.set_name} {r.number} · {r.condition}{r.finish !== 'normal' && ` · ${r.finish}`} · {r.language?.toUpperCase()}</span></>}</td>
                <td className="p-2">
                  {r.match && (
                    <div className="flex items-center gap-2">{r.match.image_url && <img src={r.match.image_url} alt="" className="w-7 rounded" />}
                      <span>{r.match.name} <span className="text-xs text-gray-500">{r.match.set_id ? `${setCode(r.match.set_id)} ${r.match.number}` : r.match.code}</span></span></div>
                  )}
                  {r.status === 'ambiguous' && r.candidates && (
                    <div className="flex flex-wrap gap-2 mt-1">
                      {r.candidates.map(c => (
                        <button key={c.id} onClick={() => fix(r.line, { card_id: c.id })} className="border dark:border-gray-700 rounded p-1 w-16 text-left hover:border-indigo-500">
                          {c.image_url && <img src={c.image_url} alt="" loading="lazy" className="w-full rounded" />}
                          <div className="text-[10px]">{setCode(c.set_id)} {c.number}{c.rarity && ` · ${c.rarity}`}</div>
                        </button>
                      ))}
                    </div>
                  )}
                  {r.error && <div className="text-xs text-red-400">{r.error}</div>}
                </td>
                <td className="p-2 text-right">{r.quantity}</td>
                <td className="p-2 whitespace-nowrap">
                  <span className={STATUS[r.status]?.tone}>{STATUS[r.status]?.label ?? r.status}</span>
                  {batch.status === 'preview' && r.status !== 'error' && (
                    <button onClick={() => fix(r.line, { skip: r.status !== 'skipped' })} className="block text-xs text-gray-500 hover:underline">{r.status === 'skipped' ? 'incluir' : 'omitir'}</button>
                  )}
                </td>
              </tr>
            ))}
            {rows.length === 0 && <tr><td colSpan={5}><MascotEmpty pose="thumbsup" title="Nada en este filtro" /></td></tr>}
          </tbody>
        </table>
      </div>
    </div>
  )
}
