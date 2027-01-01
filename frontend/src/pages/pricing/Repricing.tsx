// E4 task 12 (R9): prices whose suggestion moved past the threshold in the nightly check.
// Nothing changes until staff accepts; every accepted change goes to the activity log.
import { useCallback, useEffect, useMemo, useState } from 'react'
import { api } from '../../services/api'
import { formatMXN } from '../../services/money'
import { finishName } from '../../services/finish'
import { useToast } from '../../components/Toast'

interface Row {
  id: number; code: string; name: string; game_id: string | null; category_id: string; condition: string | null
  finish: string | null; language: string | null; card_id: string | null; quantity: number
  current_cents: number | null; suggested_cents: number; diff_cents: number; diff_pct: number | null; flag: 'up' | 'down'
  market_change_pct: number | null; market_mxn_cents?: number | null; market_usd_cents?: number | null
  set_code?: string | null; set_name?: string | null; collector_number?: string | null; treatment?: string | null; image_url?: string | null; slug?: string | null
}
interface Data { rows: Row[]; count: number; checked_at: string | null; alert_pct: number; alert_min_cents: number }

const WHEN = new Intl.DateTimeFormat('es-MX', { dateStyle: 'medium', timeStyle: 'short' })
const pct = (n: number | null) => (n == null ? '—' : `${n > 0 ? '+' : ''}${n.toLocaleString('es-MX')} %`)

export default function Repricing() {
  const [flag, setFlag] = useState<'' | 'up' | 'down'>('')
  const [q, setQ] = useState('')
  const [data, setData] = useState<Data | null>(null)
  const [selected, setSelected] = useState<Set<number>>(new Set())
  const [busy, setBusy] = useState(false)
  const toast = useToast()

  const load = useCallback(() => {
    api.get<Data>('/skus/repricing', { params: { flag: flag || undefined, q: q || undefined } })
      .then(r => { setData(r.data); setSelected(new Set()) }).catch(() => setData(null))
  }, [flag, q])
  useEffect(() => { const t = setTimeout(load, 250); return () => clearTimeout(t) }, [load])

  const rows = useMemo(() => data?.rows ?? [], [data])
  const [trends, setTrends] = useState<Record<string, { chg28_pct: number | null }>>({})
  useEffect(() => {
    const ids = [...new Set(rows.filter(r => r.card_id).map(r => r.card_id))]
    if (ids.length) api.get('/market/trends', { params: { card_ids: ids.join(',') } }).then(r => setTrends(r.data)).catch(() => {})
  }, [rows])
  const act = async (path: 'accept' | 'dismiss', ids: number[]) => {
    if (!ids.length) return
    if (path === 'accept' && ids.length > 1 && !window.confirm(`¿Cambiar ${ids.length} precios al sugerido?`)) return
    setBusy(true)
    try {
      const { data: r } = await api.post(`/skus/repricing/${path}`, { sku_ids: ids })
      toast(path === 'accept' ? `${r.updated} ${r.updated === 1 ? 'precio actualizado' : 'precios actualizados'}${r.skipped ? ` · ${r.skipped} sin cambio` : ''}` : `${r.dismissed} ocultos hasta la próxima revisión`)
      load()
    } finally { setBusy(false) }
  }
  const toggle = (id: number) => setSelected(s => { const n = new Set(s); if (n.has(id)) n.delete(id); else n.add(id); return n })
  const all = rows.length > 0 && rows.every(r => selected.has(r.id))
  const effect = rows.filter(r => selected.has(r.id)).reduce((n, r) => n + r.diff_cents * Math.max(r.quantity, 0), 0)

  return (
    <div className="p-6 max-w-6xl">
      <h1 className="text-2xl font-bold mb-1">Repreciar</h1>
      <p className="text-sm text-gray-500 mb-4">
        Productos cuyo precio sugerido (mercado × tu regla, con IVA y redondeo) se aleja más del {data?.alert_pct ?? 10} % y de {formatMXN(data?.alert_min_cents ?? 1000)} del precio actual.
        {' '}{data?.checked_at ? `Revisión: ${WHEN.format(new Date(`${data.checked_at}Z`))}.` : 'Se revisa cada noche (20:00).'} Ningún precio cambia hasta que lo aceptes.
      </p>

      <div className="flex flex-wrap items-center gap-2 mb-4">
        {([['', 'Todos'], ['up', '▲ Abajo del mercado'], ['down', '▼ Arriba del mercado']] as const).map(([k, l]) => (
          <button key={k} onClick={() => setFlag(k)} className={`px-3 py-1.5 rounded border text-sm ${flag === k ? 'bg-indigo-600 border-indigo-600 text-white' : 'dark:border-gray-700'}`}>{l}</button>
        ))}
        <input value={q} onChange={e => setQ(e.target.value)} placeholder="Buscar…" className="border dark:border-gray-700 dark:bg-gray-800 rounded px-3 py-1.5 text-sm" />
        <div className="ml-auto flex gap-2">
          <button disabled={busy || !selected.size} onClick={() => act('dismiss', [...selected])} className="px-3 py-1.5 rounded border dark:border-gray-700 text-sm disabled:opacity-50">Ignorar seleccionados</button>
          <button disabled={busy || !selected.size} onClick={() => act('accept', [...selected])} className="px-3 py-1.5 rounded bg-indigo-600 text-white text-sm disabled:opacity-50">
            Aceptar {selected.size || ''} seleccionados
          </button>
          <button disabled={busy || !rows.length} onClick={() => act('accept', rows.map(r => r.id))} className="px-3 py-1.5 rounded bg-green-600 text-white text-sm disabled:opacity-50">Aceptar todos ({rows.length})</button>
        </div>
      </div>
      {selected.size > 0 && <p className="text-xs text-gray-500 mb-2">Con lo seleccionado, el valor de tu inventario a precio de venta cambia {effect >= 0 ? '+' : '−'}{formatMXN(Math.abs(effect))}.</p>}

      {!data ? <p className="text-gray-500">Cargando…</p> : rows.length === 0 ? (
        <p className="text-gray-500 bg-white dark:bg-gray-800 rounded shadow p-6 text-sm">{data.checked_at ? 'Todo en rango. Nada por repreciar.' : 'Aún no hay revisión; corre cada noche.'}</p>
      ) : (
        <div className="bg-white dark:bg-gray-800 rounded shadow overflow-x-auto">
          <table className="w-full text-sm">
            <thead><tr className="text-left text-xs text-gray-500 uppercase border-b dark:border-gray-700">
              <th className="p-2 w-8"><input type="checkbox" checked={all} onChange={() => setSelected(all ? new Set() : new Set(rows.map(r => r.id)))} aria-label="Seleccionar todos" /></th>
              <th className="p-2">Producto</th><th className="p-2 text-right">Exist.</th><th className="p-2 text-right">Actual</th>
              <th className="p-2 text-right">Sugerido</th><th className="p-2 text-right" title="Precio de mercado (TCGplayer / Scryfall) de esta impresión y acabado">Mercado</th><th className="p-2 text-right">Diferencia</th>
              <th className="p-2 text-right" title="Cambio del precio de mercado desde el día anterior">Mercado (día)</th><th className="p-2" />
            </tr></thead>
            <tbody>
              {rows.map(r => (
                <tr key={r.id} className="border-t dark:border-gray-700">
                  <td className="p-2"><input type="checkbox" checked={selected.has(r.id)} onChange={() => toggle(r.id)} aria-label={`Seleccionar ${r.name}`} /></td>
                  <td className="p-2">
                    <div className="flex items-center gap-2">
                      {r.image_url && <img src={r.image_url} alt="" className="w-8 rounded" loading="lazy" />}
                      <div>
                        <span className="font-medium">{r.name.split(' · ')[0]}</span>
                        {r.card_id && <span className="block text-xs">
                          <span className="font-semibold">{r.set_code?.toUpperCase()} #{r.collector_number}</span>
                          {r.treatment && <span className="ml-1 text-amber-500">{r.treatment}</span>}
                          <span className="ml-1 text-indigo-400">{finishName(r.finish)}</span>
                          {r.slug && <a href={`/carta/${r.slug}`} target="_blank" rel="noreferrer" className="ml-1 text-gray-400 hover:text-indigo-400" title={r.set_name ?? ''}>↗</a>}
                        </span>}
                        <span className="block text-xs text-gray-500">{[r.code, r.condition, r.language?.toUpperCase()].filter(Boolean).join(' · ')}</span>
                      </div>
                    </div>
                  </td>
                  <td className="p-2 text-right">{r.quantity}</td>
                  <td className="p-2 text-right">{r.current_cents ? formatMXN(r.current_cents) : '—'}</td>
                  <td className="p-2 text-right font-semibold">{formatMXN(r.suggested_cents)}</td>
                  <td className="p-2 text-right text-xs text-gray-500">{r.market_usd_cents != null ? <>US${(r.market_usd_cents / 100).toFixed(2)}<span className="block">{formatMXN(r.market_mxn_cents ?? null)}</span></> : '—'}
                    {(() => { const t = trends[`${r.card_id}|${r.finish ?? 'normal'}`]?.chg28_pct; return t == null ? null : <span className={`block ${t > 0 ? 'text-green-500' : t < 0 ? 'text-red-500' : ''}`} title="Cambio de mercado en 4 semanas">{t > 0 ? '▲' : t < 0 ? '▼' : '·'} {Math.abs(t)} % 4 sem</span> })()}</td>
                  <td className={`p-2 text-right ${r.flag === 'up' ? 'text-red-500' : 'text-amber-500'}`}>{r.flag === 'up' ? '▲' : '▼'} {formatMXN(Math.abs(r.diff_cents))} <span className="text-xs">({pct(r.diff_pct)})</span></td>
                  <td className="p-2 text-right text-xs">{pct(r.market_change_pct)}</td>
                  <td className="p-2 text-right whitespace-nowrap">
                    <button disabled={busy} onClick={() => act('accept', [r.id])} className="text-indigo-500 hover:underline text-xs mr-3">Aceptar</button>
                    <button disabled={busy} onClick={() => act('dismiss', [r.id])} className="text-gray-500 hover:underline text-xs">Ignorar</button>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </div>
  )
}
