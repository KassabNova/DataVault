import { useEffect, useState } from 'react'
import { api } from '../services/api'
import { useToast } from './Toast'

interface Run {
  id: number; status: string; trigger: string; started_at: string; finished_at: string | null
  items_total: number; items_ok: number; items_failed: number; error: string | null
  summary: { last_updated?: string; requests?: number; stats?: Record<string, number> } | null
}
interface JobRow { name: string; schedule_kind: string; schedule_value: string | null; enabled: boolean; last_run: Run | null }

const LABELS: Record<string, string> = { tcgcsv_sync: 'TCGCSV (precios, catálogo Riftbound, sellado)', price_sync: 'Precios Scryfall/TCGTracking (legacy)' }
const STATUS: Record<string, string> = {
  running: '⏳ en curso', succeeded: '✅ correcto', partial: '⚠️ con errores', failed: '❌ falló',
  interrupted: '⚠️ interrumpido', skipped: '⏭ sin datos nuevos',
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

/** Background jobs: schedule, last run, run now (Settings page). */
export default function JobsPanel() {
  const toast = useToast()
  const [jobs, setJobs] = useState<JobRow[]>([])
  const load = () => api.get('/jobs').then(r => setJobs(r.data)).catch(() => {})
  useEffect(() => {
    load()
    const t = setInterval(load, 10000)
    return () => clearInterval(t)
  }, [])

  const runNow = async (name: string, force = false) => {
    try {
      await api.post(`/jobs/${name}/run`, { params: force ? { force: true } : {} })
      toast('Iniciado'); load()
    } catch (e: any) { toast(e?.response?.data?.detail || 'No se pudo iniciar', 'error') }
  }

  return (
    <div className="space-y-2">
      {jobs.map(j => {
        const r = j.last_run
        return (
          <div key={j.name} className="border dark:border-gray-700 rounded p-4 bg-white dark:bg-gray-800 flex items-start justify-between gap-4 flex-wrap">
            <div className="text-sm min-w-0">
              <div className="font-medium">{LABELS[j.name] ?? j.name}</div>
              <div className="text-xs text-gray-500">{schedule(j)}{!j.enabled && ' · desactivado'}</div>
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
              <button onClick={() => runNow(j.name)} disabled={r?.status === 'running'}
                className="bg-indigo-600 text-white px-3 py-1.5 rounded text-sm disabled:opacity-40">Ejecutar ahora</button>
              {j.name === 'tcgcsv_sync' && (
                <button onClick={() => runNow(j.name, true)} disabled={r?.status === 'running'} title="Descarga aunque TCGCSV no tenga datos nuevos"
                  className="border dark:border-gray-600 px-3 py-1.5 rounded text-sm disabled:opacity-40">Forzar</button>
              )}
            </div>
          </div>
        )
      })}
    </div>
  )
}
