import { useEffect, useState } from 'react'
import { api } from '../services/api'
import { useToast } from './Toast'

interface Run {
  id: number; status: string; trigger: string; started_at: string; finished_at: string | null
  items_total: number; items_ok: number; items_failed: number; error: string | null
  summary: { last_updated?: string; requests?: number; games?: Record<string, unknown> } | null
}
interface JobRow { name: string; schedule_kind: string; schedule_value: string | null; enabled: boolean; last_run: Run | null }
interface GameRow {
  id: string; name: string; enabled: boolean; catalog_source: string | null; tcgcsv_category_id: number | null
  last_sync: { status: string | null; at: string | null; data_date: string | null } | null
  failed_files: unknown[]
}

const LABELS: Record<string, string> = {
  tcgcsv_sync: 'TCGCSV: precios, sellado y catálogo de Riftbound',
  price_sync: 'Precios Scryfall / TCGTracking (legacy)',
  nightly_backup: 'Respaldo nocturno (base de datos y archivos)',
  reengagement_emails: 'Correos a clientes que no vienen',
}
const STATUS: Record<string, string> = {
  running: '⏳ en curso', succeeded: '✅ correcto', partial: '⚠️ con errores', failed: '❌ falló',
  interrupted: '⚠️ interrumpido', skipped: '⏭ sin datos nuevos', ok: '✅ correcto',
}

function when(iso: string | null) {
  if (!iso) return '—'
  return new Date(iso.endsWith('Z') ? iso : `${iso}Z`).toLocaleString()
}
function schedule(j: JobRow) {
  if (j.schedule_kind === 'daily_utc') return `diario ${j.schedule_value} UTC`
  if (j.schedule_kind === 'interval') return `cada ${Math.round(Number(j.schedule_value) / 3600)} h`
  return 'manual'
}

/** Which enabled games each job covers (mirrors the backend job planning). */
function gamesFor(job: string, games: GameRow[]): GameRow[] {
  const enabled = games.filter(g => g.enabled)
  if (job === 'tcgcsv_sync') {
    return enabled.filter(g => g.tcgcsv_category_id)
      .sort((a, b) => (a.id !== 'riftbound' ? 1 : 0) - (b.id !== 'riftbound' ? 1 : 0) || a.name.localeCompare(b.name))
  }
  if (job === 'price_sync') return enabled.filter(g => g.catalog_source !== 'tcgcsv')
  return []
}

/** Background jobs: schedule, last run, games covered, run now (Settings page). */
export default function JobsPanel() {
  const toast = useToast()
  const [jobs, setJobs] = useState<JobRow[]>([])
  const [games, setGames] = useState<GameRow[]>([])
  const load = () => {
    api.get('/jobs').then(r => setJobs(r.data)).catch(() => {})
    api.get('/admin/games').then(r => setGames(r.data)).catch(() => {})
  }
  useEffect(() => {
    load()
    const t = setInterval(load, 10000)
    return () => clearInterval(t)
  }, [])

  const runNow = async (name: string, params: Record<string, unknown> = {}) => {
    try {
      await api.post(`/jobs/${name}/run`, { params })
      toast('Iniciado'); load()
    } catch (e: any) { toast(e?.response?.data?.detail || 'No se pudo iniciar', 'error') }
  }

  return (
    <div className="space-y-2">
      {jobs.map(j => {
        const r = j.last_run
        const covered = gamesFor(j.name, games)
        const busy = r?.status === 'running'
        return (
          <div key={j.name} className="border dark:border-gray-700 rounded p-4 bg-white dark:bg-gray-800">
            <div className="flex items-start justify-between gap-4 flex-wrap">
              <div className="text-sm min-w-0">
                <div className="font-medium">{LABELS[j.name] ?? j.name}</div>
                <div className="text-xs text-gray-500">{schedule(j)}{!j.enabled && ' · desactivado'} · {covered.length} juego{covered.length === 1 ? '' : 's'} activo{covered.length === 1 ? '' : 's'}</div>
                {r ? (
                  <div className="text-xs text-gray-500 mt-1">
                    Última: {STATUS[r.status] ?? r.status} · {when(r.started_at)} · {r.items_ok}/{r.items_total} ok
                    {r.summary?.last_updated && ` · datos TCGCSV ${r.summary.last_updated.slice(0, 10)}`}
                    {r.summary?.requests !== undefined && ` · ${r.summary.requests} solicitudes`}
                    {r.error && <div className="text-red-500">{r.error}</div>}
                  </div>
                ) : <div className="text-xs text-gray-400 mt-1">Nunca se ha ejecutado</div>}
              </div>
              <div className="flex gap-2">
                <button onClick={() => runNow(j.name)} disabled={busy}
                  className="bg-indigo-600 text-white px-3 py-1.5 rounded text-sm disabled:opacity-40">Ejecutar todo</button>
                {j.name === 'tcgcsv_sync' && (
                  <button onClick={() => runNow(j.name, { force: true })} disabled={busy} title="Descarga aunque TCGCSV no tenga datos nuevos"
                    className="border dark:border-gray-600 px-3 py-1.5 rounded text-sm disabled:opacity-40">Forzar</button>
                )}
              </div>
            </div>

            {covered.length > 0 && (
              <table className="w-full text-xs mt-3 border-t dark:border-gray-700">
                <tbody>
                  {covered.map(g => (
                    <tr key={g.id} className="border-b last:border-b-0 dark:border-gray-700">
                      <td className="py-1.5 font-medium">{g.name}</td>
                      {j.name === 'tcgcsv_sync' ? (
                        <>
                          <td className="py-1.5 text-gray-500">
                            {g.last_sync
                              ? <>{STATUS[g.last_sync.status ?? ''] ?? g.last_sync.status} · datos {g.last_sync.data_date ?? '—'} · {when(g.last_sync.at)}</>
                              : 'pendiente: se descargará en la próxima ejecución'}
                            {g.failed_files.length > 0 && <span className="text-amber-600"> · {g.failed_files.length} archivo(s) con error</span>}
                          </td>
                          <td className="py-1.5 text-right">
                            <button onClick={() => runNow('tcgcsv_sync', { games: [g.id], force: true })} disabled={busy}
                              className="underline text-indigo-600 disabled:opacity-40 disabled:no-underline">Ejecutar solo este</button>
                          </td>
                        </>
                      ) : (
                        <td className="py-1.5 text-gray-500" colSpan={2}>precios de {g.catalog_source === 'scryfall' ? 'Scryfall' : 'TCGTracking'}</td>
                      )}
                    </tr>
                  ))}
                </tbody>
              </table>
            )}
          </div>
        )
      })}
    </div>
  )
}
