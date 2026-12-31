// System page (E6 task 9, R7): is the server healthy? Version, database,
// disks, backups, background jobs and data freshness in one place.
import { useCallback, useEffect, useState } from 'react'
import { Link } from 'react-router-dom'
import { api } from '../../services/api'
import { useSession } from '../../app/session'
import { Mascot } from '../../components/Mascot'
import { errorText, utc } from '../pos/util'
import ImageMirrorPanel from '../../components/ImageMirrorPanel'

interface Disk { path: string; total_bytes: number; free_bytes: number; used_pct: number }
interface Run { id: number; status: string; started_at: string | null; finished_at: string | null; error: string | null; items_ok: number; items_total: number }
interface Status {
  version: string; env: string; now: string
  database: { path: string; bytes: number; sqlite: string; revision: string }
  disks: { data: Disk | null; backup: Disk | null }
  backup: { dir: string | null; problem: string | null; overdue: string | null
    last: { status: string; day: string; finished_at: string; items: Record<string, { status: string; result: { gz_bytes?: number; copied?: number } | null; error: string | null }> } | null }
  jobs: { name: string; enabled: boolean; schedule_kind: string; schedule_value: string | null; last_run: Run | null }[]
  failed_items: number; tcgcsv: { game_id: string; name: string; data_date: string | null; status: string | null }[]
}

const JOB: Record<string, string> = { reengagement_emails: 'Correos de regreso', nightly_backup: 'Respaldo nocturno', tcgcsv_sync: 'Catálogo y precios TCGCSV', scryfall_sync: 'Magic (Scryfall)', image_mirror_plan: 'Imágenes: planear', image_mirror_fetch: 'Imágenes: descargar', image_mirror_recheck: 'Imágenes: revisar cambios', image_mirror_verify: 'Imágenes: verificar', image_variants: 'Imágenes: tamaños' }
const RUN: Record<string, string> = { succeeded: 'bien', partial: 'con errores', failed: 'falló', interrupted: 'interrumpido', skipped: 'sin cambios', running: 'corriendo' }
const WHEN = new Intl.DateTimeFormat('es-MX', { dateStyle: 'medium', timeStyle: 'short' })
const fmtBytes = (n: number) => (n >= 1e9 ? `${(n / 1e9).toFixed(1)} GB` : n >= 1e6 ? `${(n / 1e6).toFixed(0)} MB` : `${Math.round(n / 1e3)} KB`)
const ago = (iso: string | null, now: string) => {
  if (!iso) return '—'
  const h = (utc(now).getTime() - utc(iso).getTime()) / 3.6e6
  return h < 1 ? `hace ${Math.max(1, Math.round(h * 60))} min` : h < 48 ? `hace ${Math.round(h)} h` : `hace ${Math.round(h / 24)} días`
}

type Level = 'ok' | 'warn' | 'bad'
const TONE: Record<Level, string> = { ok: 'border-green-500/40', warn: 'border-amber-500/50', bad: 'border-red-500/60' }
const DOT: Record<Level, string> = { ok: 'bg-green-400', warn: 'bg-amber-400', bad: 'bg-red-500' }

export default function SystemPage() {
  const { isOwner } = useSession()
  const [s, setS] = useState<Status | null>(null)
  const [error, setError] = useState<string | null>(null)
  const load = useCallback(() => api.get<Status>('/system/status').then(r => { setS(r.data); setError(null) }).catch(e => setError(errorText(e))), [])
  useEffect(() => { load(); const t = setInterval(load, 30000); return () => clearInterval(t) }, [load])
  if (error) return <p className="p-6 text-red-400">{error}</p>
  if (!s) return <p className="p-6 text-gray-500">Cargando…</p>

  const backupLevel: Level = s.backup.problem || s.backup.overdue || s.backup.last?.status === 'failed' ? 'bad' : s.backup.last?.status === 'ok' ? 'ok' : 'warn'
  // What matters is room for the database and a few days of backups, not the percentage of a big disk.
  const diskLevel = (d: Disk | null): Level => (!d ? 'warn' : d.free_bytes < 5e9 ? 'bad' : d.free_bytes < 20e9 ? 'warn' : 'ok')
  const badJobs = s.jobs.filter(j => j.enabled && j.last_run && ['failed', 'partial', 'interrupted'].includes(j.last_run.status))
  const stale = s.tcgcsv.filter(t => !t.data_date || (utc(s.now).getTime() - new Date(`${t.data_date}T12:00:00`).getTime()) / 8.64e7 > 3)
  const levels: Level[] = [backupLevel, diskLevel(s.disks.data), badJobs.length ? 'warn' : 'ok', stale.length ? 'warn' : 'ok']
  const overall: Level = levels.includes('bad') ? 'bad' : levels.includes('warn') ? 'warn' : 'ok'
  const db = s.backup.last?.items?.database

  return (
    <div className="p-6 max-w-6xl">
      <div className="flex items-center gap-4 mb-6">
        <Mascot pose={overall === 'ok' ? 'thumbsup' : overall === 'bad' ? 'tableflip' : 'tablet'} className="w-24" />
        <div className="mr-auto">
          <h1 className="text-2xl font-bold">Sistema</h1>
          <p className={overall === 'ok' ? 'text-green-400' : overall === 'bad' ? 'text-red-400' : 'text-amber-400'}>
            {overall === 'ok' ? 'Todo en orden.' : overall === 'bad' ? 'Hay algo que atender hoy.' : 'Funciona, con avisos.'}</p>
        </div>
        <div className="text-right text-xs text-gray-500">
          <div>Versión <span className="font-mono text-gray-300">{s.version}</span>{s.env !== 'production' && ` · ${s.env}`}</div>
          <div>Actualizado {WHEN.format(utc(s.now))}</div>
          {isOwner && <Link to="/tienda/actividad" className="text-indigo-400 hover:underline">Ver actividad →</Link>}
        </div>
      </div>

      <div className="grid md:grid-cols-2 gap-4">
        <Card title="Respaldo" level={backupLevel}>
          {s.backup.problem && <p className="text-red-400 text-sm mb-2">{s.backup.problem}</p>}
          {s.backup.overdue && <p className="text-red-400 text-sm mb-2">{s.backup.overdue}</p>}
          {s.backup.last ? (
            <dl className="text-sm space-y-1">
              <Row k="Último" v={`${WHEN.format(utc(s.backup.last.finished_at))} (${ago(s.backup.last.finished_at, s.now)})`} />
              <Row k="Resultado" v={s.backup.last.status === 'ok' ? 'correcto' : s.backup.last.status} />
              {db?.result?.gz_bytes && <Row k="Base de datos" v={`${fmtBytes(db.result.gz_bytes)} comprimida, verificada`} />}
              <Row k="Carpeta" v={s.backup.dir ?? '—'} />
            </dl>
          ) : <p className="text-sm text-gray-500">Todavía no hay respaldos. Prepara el disco (docs/DEPLOYMENT.md §8) y ejecútalo desde Tareas programadas.</p>}
        </Card>

        <Card title="Discos y base de datos" level={diskLevel(s.disks.data)}>
          <dl className="text-sm space-y-1">
            <Row k="Base de datos" v={`${fmtBytes(s.database.bytes)} · revisión ${s.database.revision} · SQLite ${s.database.sqlite}`} />
            {(['data', 'backup'] as const).map(k => {
              const d = s.disks[k]
              return (
                <div key={k}>
                  <Row k={k === 'data' ? 'Disco de datos' : 'Disco de respaldo'} v={d ? `${fmtBytes(d.free_bytes)} libres de ${fmtBytes(d.total_bytes)}` : 'no disponible'} />
                  {d && <div className="h-1.5 bg-gray-100 dark:bg-gray-900 rounded mt-1"><div className={`h-full rounded ${DOT[diskLevel(d)]}`} style={{ width: `${d.used_pct}%` }} /></div>}
                </div>
              )
            })}
          </dl>
        </Card>

        <Card title="Tareas programadas" level={badJobs.length ? 'warn' : 'ok'}>
          <table className="w-full text-sm">
            <tbody>
              {s.jobs.map(j => (
                <tr key={j.name} className="border-t dark:border-gray-700 first:border-0">
                  <td className="py-1.5">{JOB[j.name] ?? j.name}{!j.enabled && <span className="text-xs text-gray-500"> (apagada)</span>}
                    <div className="text-xs text-gray-500">{j.schedule_kind === 'daily_utc' ? `diaria ${j.schedule_value} UTC` : j.schedule_kind}</div></td>
                  <td className="py-1.5 text-right">
                    {j.last_run ? <><span className={['failed', 'partial', 'interrupted'].includes(j.last_run.status) ? 'text-red-400' : 'text-green-400'}>{RUN[j.last_run.status] ?? j.last_run.status}</span>
                      <div className="text-xs text-gray-500">{ago(j.last_run.finished_at ?? j.last_run.started_at, s.now)}</div></> : <span className="text-gray-500">nunca</span>}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
          {s.failed_items > 0 && <p className="text-xs text-amber-400 mt-2">{s.failed_items} archivos o pasos fallidos sin revisar: ver el aviso en el Dashboard.</p>}
          <Link to="/tienda/configuracion" className="text-xs text-indigo-400 hover:underline">Configurar o ejecutar en Configuración →</Link>
        </Card>

        <Card title="Datos de precios" level={stale.length ? 'warn' : 'ok'}>
          <table className="w-full text-sm">
            <tbody>
              {s.tcgcsv.map(t => (
                <tr key={t.game_id} className="border-t dark:border-gray-700 first:border-0">
                  <td className="py-1.5">{t.name}</td>
                  <td className={`py-1.5 text-right ${stale.includes(t) ? 'text-amber-400' : ''}`}>{t.data_date ? `datos del ${t.data_date}` : 'sin sincronizar'}</td>
                </tr>
              ))}
            </tbody>
          </table>
          <p className="text-xs text-gray-500 mt-2">Más de 3 días sin datos nuevos se marca en amarillo.</p>
        </Card>

        <Card title="Imágenes (copia local)" level="ok">
          <ImageMirrorPanel />
        </Card>
      </div>
    </div>
  )
}

function Card({ title, level, children }: { title: string; level: Level; children: React.ReactNode }) {
  return (
    <section className={`bg-white dark:bg-gray-800 rounded p-4 border-l-4 ${TONE[level]}`}>
      <h2 className="flex items-center gap-2 text-xs font-semibold text-gray-500 uppercase mb-3"><span className={`w-2 h-2 rounded-full ${DOT[level]}`} />{title}</h2>
      {children}
    </section>
  )
}

function Row({ k, v }: { k: string; v: string }) {
  return <div className="flex justify-between gap-4"><dt className="text-gray-500">{k}</dt><dd className="text-right break-all">{v}</dd></div>
}
