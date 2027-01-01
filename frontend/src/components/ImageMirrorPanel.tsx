// E7 R8: the image mirror on Sistema. Staff see progress; the owner pauses, resumes, retries and confirms placeholders.
import { useCallback, useEffect, useState } from 'react'
import { api } from '../services/api'
import { useSession } from '../app/session'
import { useToast } from './Toast'

interface Src { source: string; host: string; pending: number; ok: number; failed: number; source_gone: number; disabled: number; total: number
  done_pct: number; originals_bytes: number; remaining_bytes: number; eta_seconds: number; paused_until: string | null; pause_reason: string | null }
interface Fail { id: number; subject_id: string; face: string; source: string; status: string; url: string; http_status: number | null; error: string | null; attempts: number }
interface Status { enabled: boolean; paused: boolean; sources: Src[]; games: ({ game_id: string } & Record<string, number | string>)[]; eta_seconds: number
  disk: { originals_bytes: number; variants_bytes: number; free_bytes: number | null; min_free_bytes: number; low: boolean }
  placeholder_candidates: { source: string; sha256: string; assets: number; url: string }[]; recent_errors: Fail[] }

const SRC: Record<string, string> = { scryfall: 'Scryfall (Magic)', tcgplayer: 'TCGplayer (otros juegos y sellado)' }
const bytes = (n: number | null) => (n == null ? '—' : n >= 1e9 ? `${(n / 1e9).toFixed(1)} GB` : n >= 1e6 ? `${(n / 1e6).toFixed(0)} MB` : `${Math.round(n / 1e3)} KB`)
const dur = (s: number) => (s <= 0 ? '—' : s < 3600 ? `${Math.ceil(s / 60)} min` : s < 172800 ? `${(s / 3600).toFixed(1)} h` : `${(s / 86400).toFixed(1)} días`)

export default function ImageMirrorPanel() {
  const { isOwner } = useSession()
  const toast = useToast()
  const [s, setS] = useState<Status | null>(null)
  const [busy, setBusy] = useState(false)
  const load = useCallback(() => api.get<Status>('/images/status').then(r => setS(r.data)).catch(() => setS(null)), [])
  useEffect(() => { load(); const t = setInterval(load, 30000); return () => clearInterval(t) }, [load])
  if (!s) return <p className="text-sm text-gray-500">Cargando…</p>
  const act = async (path: string, body?: object, msg?: (d: Record<string, number>) => string) => {
    setBusy(true)
    try { const { data } = await api.post(`/images/${path}`, body ?? {}); if (msg) toast(msg(data)); load() } catch { toast('No se pudo', 'error') } finally { setBusy(false) }
  }
  const total = s.sources.reduce((n, x) => n + x.total, 0)
  return (
    <div className="space-y-3 text-sm">
      <p className={s.enabled ? 'text-gray-300' : 'text-amber-400'}>
        {!s.enabled ? 'Descargas apagadas: se activan en Configuración → Imágenes, solo en el servidor de la tienda (unos 40 GB).'
          : s.paused ? 'En pausa.' : total ? `Descargando · tiempo restante estimado ${dur(s.eta_seconds)}.` : 'Sin imágenes planeadas todavía.'}
      </p>
      {s.sources.map(x => (
        <div key={x.source}>
          <div className="flex justify-between gap-2"><span>{SRC[x.source] ?? x.source}</span>
            <span className="text-gray-500">{x.ok.toLocaleString('es-MX')} / {x.total.toLocaleString('es-MX')} · {bytes(x.originals_bytes)}{x.pending + x.failed ? ` · faltan ${bytes(x.remaining_bytes)}, ${dur(x.eta_seconds)}` : ''}</span></div>
          <div className="h-1.5 bg-gray-100 dark:bg-gray-900 rounded mt-1"><div className="h-full rounded bg-indigo-500" style={{ width: `${x.done_pct}%` }} /></div>
          <p className="text-xs text-gray-500 mt-0.5">{x.pending.toLocaleString('es-MX')} pendientes{x.failed ? <span className="text-red-400"> · {x.failed} con error</span> : null}{x.source_gone ? <span className="text-amber-400"> · {x.source_gone} ya no están en la fuente (se sirve la copia local)</span> : null}
            {x.paused_until && <span className="text-amber-400"> · {x.host} en pausa: {x.pause_reason}</span>}</p>
        </div>
      ))}
      <p className="text-xs text-gray-500">Disco: originales {bytes(s.disk.originals_bytes)} · tamaños web {bytes(s.disk.variants_bytes)} · libre {bytes(s.disk.free_bytes)}{s.disk.low && <span className="text-red-400"> · menos del mínimo ({bytes(s.disk.min_free_bytes)}): descargas detenidas</span>}</p>
      {s.games.length > 0 && (
        <details className="text-xs"><summary className="cursor-pointer text-gray-400">Por juego</summary>
          <table className="mt-1 w-full"><tbody>{s.games.map(g => (
            <tr key={g.game_id} className="border-t dark:border-gray-700"><td className="py-1">{g.game_id}</td>
              <td className="text-right">{Number(g.ok).toLocaleString('es-MX')} listas · {Number(g.pending).toLocaleString('es-MX')} pendientes{Number(g.failed) ? ` · ${g.failed} error` : ''}{Number(g.disabled) ? ` · ${g.disabled} apagadas` : ''}</td></tr>))}</tbody></table>
        </details>
      )}
      {s.placeholder_candidates.length > 0 && (
        <div className="border border-amber-500/40 rounded p-2">
          <p className="font-semibold text-amber-400 text-xs">¿Imagen de «no disponible»?</p>
          <p className="text-xs text-gray-500">La misma imagen llegó para muchas cartas distintas. Si es un marcador de la fuente, confírmalo y se descarta.</p>
          {s.placeholder_candidates.map(c => (
            <div key={c.sha256} className="flex items-center gap-3 mt-2">
              <img src={c.url} alt="" className="w-12 rounded" />
              <span className="text-xs flex-1">{c.source} · {c.assets} cartas</span>
              {isOwner && <button disabled={busy} onClick={() => act('placeholders', { source: c.source, sha256: c.sha256 }, d => `${d.assets_reset} cartas vuelven a intentarse`)} className="text-xs text-amber-400 hover:underline">Es un marcador</button>}
            </div>
          ))}
        </div>
      )}
      {s.recent_errors.length > 0 && (
        <details className="text-xs"><summary className="cursor-pointer text-gray-400">Errores recientes ({s.recent_errors.length})</summary>
          <ul className="mt-1 space-y-1">{s.recent_errors.map(f => (
            <li key={f.id}><span className="font-mono">{f.subject_id}</span>{f.face !== 'front' ? ` (${f.face})` : ''} · {f.http_status ?? ''} {f.error} <span className="text-gray-500">({f.attempts} intentos)</span></li>))}</ul>
        </details>
      )}
      {isOwner && (
        <div className="flex flex-wrap gap-2 pt-1">
          {s.paused ? <button disabled={busy} onClick={() => act('resume')} className="border dark:border-gray-700 rounded px-3 py-1 text-xs">Reanudar</button>
            : <button disabled={busy} onClick={() => act('pause')} className="border dark:border-gray-700 rounded px-3 py-1 text-xs">Pausar</button>}
          <button disabled={busy || !s.sources.some(x => x.failed)} onClick={() => act('retry-failed', {}, d => `${d.reset} para reintentar`)} className="border dark:border-gray-700 rounded px-3 py-1 text-xs">Reintentar errores</button>
          <button disabled={busy} onClick={() => act('plan', {}, () => 'Planeando imágenes nuevas')} className="border dark:border-gray-700 rounded px-3 py-1 text-xs">Buscar imágenes nuevas</button>
        </div>
      )}
    </div>
  )
}
