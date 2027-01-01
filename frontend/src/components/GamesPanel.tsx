import { useEffect, useState } from 'react'
import { api } from '../services/api'
import { refreshGames } from '../services/games'
import { useToast } from './Toast'
import { errorText } from '../pages/pos/util'

interface GameRow {
  id: string; name: string; enabled: boolean; enabled_at: string | null
  catalog_source: string | null; price_source: string | null; tcgcsv_category_id: number | null
  counts: { sets: number; cards: number; sealed: number; priced_cards: number }
  last_sync: { status: string | null; at: string | null; data_date: string | null; error: string | null } | null
  failed_files: { group_id: number; url: string; status: string; http_status: number | null; error: string | null }[]
  stale_groups: number; unclassified_sealed: number; archive_bytes: number; sync_running: boolean
  unmatched?: { open: Record<string, number>; ignored: number; matched: number }
  scryfall?: { at: string | null; known: number; with_tcgplayer_id: number; coverage_pct: number; prices: number; missing_ids_by_layout: Record<string, number> }
}

const SOURCE: Record<string, string> = { scryfall: 'Scryfall', tcgcsv: 'TCGCSV', adapter: 'API del juego' }
const n = (v: number) => v.toLocaleString('es-MX')
function size(bytes: number) {
  if (!bytes) return '—'
  return bytes > 1e9 ? `${(bytes / 1e9).toFixed(1)} GB` : bytes > 1e6 ? `${(bytes / 1e6).toFixed(1)} MB` : `${Math.round(bytes / 1e3)} KB`
}
function when(iso: string | null) {
  return iso ? new Date(iso.endsWith('Z') ? iso : `${iso}Z`).toLocaleString() : '—'
}

/** Game support page (E4 R1): enable / disable games and see their sync state. */
export default function GamesPanel() {
  const toast = useToast()
  const [rows, setRows] = useState<GameRow[] | null>(null)
  const [busy, setBusy] = useState<string | null>(null)
  const [open, setOpen] = useState<string | null>(null)
  const load = () => api.get('/admin/games').then(r => setRows(r.data)).catch(() => setRows([]))
  useEffect(() => { load() }, [])

  const toggle = async (g: GameRow) => {
    const enabling = !g.enabled
    const msg = enabling
      ? `¿Activar ${g.name}? Se descargará su catálogo sellado y precios completos de TCGCSV en segundo plano.`
      : `¿Desactivar ${g.name}? Se ocultará del catálogo, tienda, POS y escáner y dejará de sincronizarse. Los datos se conservan.`
    if (!window.confirm(msg)) return
    setBusy(g.id)
    try {
      const { data } = await api.post(`/admin/games/${g.id}/${enabling ? 'enable' : 'disable'}`)
      if (enabling) {
        toast(data.full_download === 'started' ? 'Activado; descarga completa iniciada'
          : data.full_download === 'queued_for_next_run' ? 'Activado; se descargará en la próxima sincronización' : 'Activado')
      } else toast('Desactivado')
      await Promise.all([load(), refreshGames()])
    } catch (e) { toast(errorText(e), 'error') }
    setBusy(null)
  }

  if (rows === null) return <div className="text-gray-400 text-sm">Cargando...</div>
  return (
    <div className="overflow-x-auto rounded border dark:border-gray-700 bg-white dark:bg-gray-800">
      <table className="w-full text-sm">
        <thead className="bg-gray-50 dark:bg-gray-900 text-xs text-gray-500">
          <tr>
            <th className="text-left p-2">Juego</th><th className="text-left p-2">Catálogo · precios</th>
            <th className="text-right p-2">Sets</th><th className="text-right p-2">Cartas</th>
            <th className="text-right p-2">Con precio</th><th className="text-right p-2">Sellado</th>
            <th className="text-left p-2">Última sincronización</th><th className="text-right p-2">Archivo</th><th className="p-2"></th>
          </tr>
        </thead>
        <tbody>
          {rows.map(g => {
            const issues = g.failed_files.length + (g.unclassified_sealed ? 1 : 0) + (g.unmatched?.open.other ? 1 : 0)
            return [
              <tr key={g.id} className={`border-t dark:border-gray-700 ${g.enabled ? '' : 'opacity-60'}`}>
                <td className="p-2 font-medium whitespace-nowrap">{g.name}{g.scryfall && <div className="text-[11px] font-normal text-gray-500" title={Object.entries(g.scryfall.missing_ids_by_layout).map(([k, v]) => `${k}: ${n(v)}`).join(', ')}>Scryfall: {g.scryfall.coverage_pct} % con id de TCGplayer · {n(g.scryfall.prices)} precios</div>}</td>
                <td className="p-2 text-xs text-gray-500 whitespace-nowrap">{SOURCE[g.catalog_source ?? ''] ?? '—'} · {SOURCE[g.price_source ?? ''] ?? '—'}</td>
                <td className="p-2 text-right tabular-nums">{n(g.counts.sets)}</td>
                <td className="p-2 text-right tabular-nums">{n(g.counts.cards)}</td>
                <td className="p-2 text-right tabular-nums">{n(g.counts.priced_cards)}</td>
                <td className="p-2 text-right tabular-nums">{n(g.counts.sealed)}</td>
                <td className="p-2 text-xs whitespace-nowrap">
                  {g.last_sync ? (
                    <>
                      <span>{g.last_sync.status === 'ok' ? '✅' : g.last_sync.status === 'partial' ? '⚠️' : g.last_sync.status === 'running' ? '⏳' : '❌'} datos {g.last_sync.data_date ?? '—'}</span>
                      <div className="text-gray-400">{when(g.last_sync.at)}</div>
                    </>
                  ) : <span className="text-gray-400">{g.tcgcsv_category_id ? 'nunca' : 'sin TCGCSV'}</span>}
                  {issues > 0 && (
                    <button onClick={() => setOpen(open === g.id ? null : g.id)} className="block text-amber-600 underline mt-0.5">
                      {issues} aviso{issues > 1 ? 's' : ''}
                    </button>
                  )}
                </td>
                <td className="p-2 text-right text-xs text-gray-500">{size(g.archive_bytes)}</td>
                <td className="p-2 text-right">
                  <button onClick={() => toggle(g)} disabled={busy === g.id}
                    className={`px-3 py-1 rounded text-xs font-medium disabled:opacity-40 ${g.enabled ? 'border dark:border-gray-600' : 'bg-indigo-600 text-white'}`}>
                    {busy === g.id ? '...' : g.enabled ? 'Desactivar' : 'Activar'}
                  </button>
                </td>
              </tr>,
              open === g.id && (
                <tr key={`${g.id}-issues`} className="bg-amber-50 dark:bg-amber-950 text-xs">
                  <td colSpan={9} className="p-3 space-y-1">
                    {g.failed_files.map(f => (
                      <div key={f.group_id} className="font-mono break-all">
                        Archivo {f.group_id === 0 ? 'Groups.csv' : f.group_id} — {f.status}{f.http_status ? ` (HTTP ${f.http_status})` : ''}: {f.error}
                        <div className="text-gray-500">{f.url}</div>
                      </div>
                    ))}
                    {g.unclassified_sealed > 0 && <div>{g.unclassified_sealed} productos sellados sin tipo (se podrán clasificar a mano).</div>}
                    {!!g.unmatched?.open.other && <div>{n(g.unmatched.open.other)} cartas de TCGCSV sin carta en el catálogo, sin contar {n((g.unmatched.open.art ?? 0) + (g.unmatched.open.token ?? 0) + (g.unmatched.open.helper ?? 0) + (g.unmatched.open.no_number ?? 0))} de arte, fichas, temáticas o sin número. <a href="/tienda/emparejar" className="text-indigo-600">Revisar en Emparejar →</a></div>}
                  </td>
                </tr>
              ),
            ]
          })}
        </tbody>
      </table>
    </div>
  )
}
