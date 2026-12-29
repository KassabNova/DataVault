import { useEffect, useState } from 'react'
import { api } from '../services/api'
import { useToast } from './Toast'

interface Failure { game?: string; group_id: number; group: string; url: string | null; status: string; http_status: number | null; error: string | null }
interface Alert {
  id: number; job: string; status: string; synthetic?: boolean; started_at: string; error: string | null
  items_total: number; items_ok: number; items_failed: number
  summary: { failures?: Failure[]; warnings?: string[] } | null
  failed_items: { key: string; label: string | null; error: string | null }[]
}

const JOB_NAMES: Record<string, string> = {
  tcgcsv_sync: 'Sincronización de precios TCGCSV',
  price_sync: 'Sincronización de precios (Scryfall/TCGTracking)',
  nightly_backup: 'Respaldo nocturno',
  reengagement_emails: 'Correos a clientes que no vienen',
}

function when(iso: string) {
  return new Date(iso.endsWith('Z') ? iso : `${iso}Z`).toLocaleString()
}

/** Dashboard banner for failed or partial background jobs (E0 R6.6). */
export default function JobAlerts() {
  const toast = useToast()
  const [alerts, setAlerts] = useState<Alert[]>([])
  const [open, setOpen] = useState<number | null>(null)
  const load = () => api.get('/jobs/alerts').then(r => setAlerts(r.data)).catch(() => {})
  useEffect(() => { load() }, [])

  const retry = async (a: Alert) => {
    try { await api.post(`/jobs/runs/${a.id}/retry-failed`); toast('Reintentando archivos fallidos'); load() }
    catch (e: any) { toast(e?.response?.data?.detail || 'No se pudo reintentar', 'error') }
  }
  const dismiss = async (a: Alert) => { await api.post(`/jobs/runs/${a.id}/acknowledge`); load() }

  if (!alerts.length) return null
  return (
    <div className="space-y-2 mb-4">
      {alerts.map(a => {
        const failures = a.summary?.failures ?? []
        const warnings = a.summary?.warnings ?? []
        const problem = a.synthetic ? 'atrasado' : a.status === 'failed' ? 'falló' : a.status === 'interrupted' ? 'se interrumpió' : a.status === 'partial' ? 'terminó con errores' : 'aviso'
        return (
          <div key={a.id} className={`rounded border p-3 text-sm ${a.status === 'failed' ? 'bg-red-50 border-red-200 dark:bg-red-950 dark:border-red-900' : 'bg-amber-50 border-amber-200 dark:bg-amber-950 dark:border-amber-900'}`}>
            <div className="flex items-start justify-between gap-3 flex-wrap">
              <div>
                <span className="font-semibold">⚠️ {JOB_NAMES[a.job] ?? a.job} {problem}</span>
                {!a.synthetic && <span className="text-xs text-gray-500 ml-2">{when(a.started_at)} · {a.items_ok}/{a.items_total} archivos ok</span>}
                {a.error && <div className="text-xs mt-1">{a.error}</div>}
                {warnings.map(w => <div key={w} className="text-xs mt-1">{w}</div>)}
              </div>
              <div className="flex gap-2">
                {(failures.length > 0 || a.failed_items.length > 0) && (
                  <button onClick={() => setOpen(open === a.id ? null : a.id)} className="text-xs underline">
                    {open === a.id ? 'Ocultar' : `Ver ${failures.length || a.failed_items.length} fallidos`}
                  </button>
                )}
                {a.failed_items.length > 0 && <button onClick={() => retry(a)} className="text-xs bg-indigo-600 text-white px-2 py-1 rounded">Reintentar fallidos</button>}
                {!a.synthetic && <button onClick={() => dismiss(a)} className="text-xs px-2 py-1 rounded border dark:border-gray-600">Descartar</button>}
              </div>
            </div>
            {open === a.id && (
              <ul className="mt-2 text-xs space-y-1">
                {failures.length > 0 ? failures.map(f => (
                  <li key={`${f.game}-${f.group_id}`} className="font-mono break-all">
                    {f.game} · {f.group} — {f.status}{f.http_status ? ` (HTTP ${f.http_status})` : ''}: {f.error}
                    {f.url && <div className="text-gray-500">{f.url}</div>}
                  </li>
                )) : a.failed_items.map(i => <li key={i.key} className="font-mono">{i.label ?? i.key}: {i.error}</li>)}
              </ul>
            )}
          </div>
        )
      })}
    </div>
  )
}
