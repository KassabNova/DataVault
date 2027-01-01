// «Emparejar»: TCGCSV singles of Magic with no card in the catalog (their TCGCSV price goes nowhere).
// Almost all are art cards, tokens and products without a number; those are hidden by default.
// Matching gives the card that TCGplayer id, so its price applies from the next TCGCSV sync.
import { useCallback, useEffect, useState } from 'react'
import { api } from '../../services/api'
import { useToast } from '../../components/Toast'
import { errorText } from '../pos/util'

interface Cand {
  id: string; name: string; set_id: string; set_name: string | null; set_code: string | null; number: string
  rarity: string | null; image: string | null; tcgplayer_id: number | null; tcgplayer_etched_id: number | null
}
interface Item {
  tcgplayer_id: number; group_id: number; set_id: string | null; set_name: string | null; name: string
  number: string | null; rarity: string | null; image: string | null; kind: string; status: string
  card_id: string | null; etched: boolean; decided_by: string | null; tcgplayer_url: string; candidates: Cand[]
}
interface Counts { open: Record<string, number>; ignored: number; matched: number }
interface Data { items: Item[]; total: number; page: number; page_size: number; counts: Counts }
interface Hit { id: string; name: string; set_id: string; collector_number: string; image_url: string | null }

const KINDS: [string, string][] = [['other', 'Por revisar'], ['art', 'Cartas de arte'], ['token', 'Fichas y emblemas'], ['helper', 'Temáticas y minijuegos'], ['no_number', 'Sin número'], ['all', 'Todas']]
const STATUSES: [string, string][] = [['open', 'Pendientes'], ['matched', 'Emparejadas'], ['ignored', 'Ignoradas'], ['all', 'Todas']]
const field = 'bg-gray-50 dark:bg-gray-900 border dark:border-gray-700 rounded px-2 py-1 text-sm'
const n = (v: number) => v.toLocaleString('es-MX')

function Pick({ item, onDone }: { item: Item; onDone: () => void }) {
  const toast = useToast()
  const [q, setQ] = useState('')
  const [hits, setHits] = useState<Hit[]>([])
  const [etched, setEtched] = useState(false)
  useEffect(() => {
    const t = setTimeout(() => {
      if (q.trim().length < 2) { setHits([]); return }
      api.get<Hit[]>('/cards/search', { params: { q: q.trim(), game: 'mtg', per_page: 8 } }).then(r => setHits(r.data)).catch(() => setHits([]))
    }, 250)
    return () => clearTimeout(t)
  }, [q])
  const match = async (card_id: string) => {
    try {
      await api.post(`/admin/unmatched/${item.tcgplayer_id}/match`, { card_id, etched })
      toast('Emparejada. Su precio de TCGCSV se aplica en la próxima sincronización.', 'success')
      onDone()
    } catch (e) { toast(errorText(e), 'error') }
  }
  const taken = (c: Cand) => (etched ? c.tcgplayer_etched_id : c.tcgplayer_id)
  return (
    <div className="space-y-1">
      {item.candidates.map(c => (
        <div key={c.id} className="flex items-center gap-2 text-xs">
          {c.image && <img src={c.image} alt="" className="w-8 rounded" loading="lazy" />}
          <span className="flex-1">{c.name} <span className="text-gray-500">· {c.set_code?.toUpperCase() ?? c.set_id} #{c.number}{taken(c) ? ` · ya tiene id ${taken(c)}` : ''}</span></span>
          <button disabled={!!taken(c)} onClick={() => match(c.id)} className="px-2 py-0.5 rounded bg-indigo-600 text-white disabled:opacity-40">Es esta</button>
        </div>
      ))}
      <div className="flex items-center gap-2">
        <input value={q} onChange={e => setQ(e.target.value)} placeholder="Buscar otra carta (nombre o set:número)" className={`${field} flex-1`} />
        <label className="text-xs flex items-center gap-1" title="El producto de TCGplayer es la versión grabada (foil etched)"><input type="checkbox" checked={etched} onChange={e => setEtched(e.target.checked)} />Etched</label>
      </div>
      {hits.map(h => (
        <button key={h.id} onClick={() => match(h.id)} className="block w-full text-left text-xs px-2 py-1 rounded hover:bg-gray-100 dark:hover:bg-gray-700">
          {h.name} <span className="text-gray-500">· {h.set_id} #{h.collector_number}</span>
        </button>
      ))}
    </div>
  )
}

export default function Unmatched() {
  const toast = useToast()
  const [kind, setKind] = useState('other')
  const [status, setStatus] = useState('open')
  const [q, setQ] = useState('')
  const [page, setPage] = useState(1)
  const [data, setData] = useState<Data | null>(null)
  const [busy, setBusy] = useState(false)

  const load = useCallback(() => {
    api.get<Data>('/admin/unmatched', { params: { kind, status, q: q || undefined, page } }).then(r => setData(r.data)).catch(() => setData(null))
  }, [kind, status, q, page])
  useEffect(() => { const t = setTimeout(load, 250); return () => clearTimeout(t) }, [load])

  const setRow = async (it: Item, s: 'open' | 'ignored') => {
    try { await api.post(`/admin/unmatched/${it.tcgplayer_id}/status`, { status: s }); load() } catch (e) { toast(errorText(e), 'error') }
  }
  const rebuild = async () => {
    setBusy(true)
    try { await api.post('/admin/unmatched/rebuild'); load() } catch (e) { toast(errorText(e), 'error') } finally { setBusy(false) }
  }
  const c = data?.counts
  const pages = data ? Math.max(1, Math.ceil(data.total / data.page_size)) : 1

  return (
    <div className="space-y-4">
      <div className="flex flex-wrap items-end justify-between gap-2">
        <div>
          <h1 className="text-2xl font-bold">Emparejar cartas de TCGCSV</h1>
          <p className="text-sm text-gray-500 max-w-3xl">
            Productos sueltos de Magic en TCGCSV que no tienen carta en el catálogo (el catálogo de Magic viene de Scryfall), así que su precio de TCGCSV no se usa.
            Las cartas de arte, fichas, cartas temáticas o de minijuegos y productos sin número casi nunca se venden sueltos; por eso «Por revisar» muestra solo el resto.
            Al emparejar, la carta toma ese id de TCGplayer y su precio se aplica en la próxima sincronización.
          </p>
        </div>
        <button onClick={rebuild} disabled={busy} className="px-3 py-1.5 rounded border dark:border-gray-600 text-sm">{busy ? 'Revisando…' : 'Revisar de nuevo'}</button>
      </div>
      <div className="flex flex-wrap gap-2 items-center text-sm">
        {KINDS.map(([k, label]) => (
          <button key={k} onClick={() => { setKind(k); setPage(1) }} className={`px-2 py-1 rounded border dark:border-gray-600 ${kind === k ? 'bg-indigo-600 text-white border-indigo-600' : ''}`}>
            {label}{c && k !== 'all' ? ` (${n(c.open[k] ?? 0)})` : ''}
          </button>
        ))}
        <select value={status} onChange={e => { setStatus(e.target.value); setPage(1) }} className={field}>
          {STATUSES.map(([k, label]) => <option key={k} value={k}>{label}{c && k === 'matched' ? ` (${n(c.matched)})` : c && k === 'ignored' ? ` (${n(c.ignored)})` : ''}</option>)}
        </select>
        <input value={q} onChange={e => { setQ(e.target.value); setPage(1) }} placeholder="Nombre" className={field} />
      </div>
      {!data ? <p className="text-gray-500 text-sm">Cargando…</p> : data.total === 0 ? (
        <p className="text-gray-500 bg-white dark:bg-gray-800 rounded shadow p-6 text-sm">
          {c && Object.values(c.open).every(v => !v) && !c.matched && !c.ignored ? 'Aún no hay lista. Se llena en la próxima sincronización de TCGCSV, o con «Revisar de nuevo».' : 'Nada aquí.'}
        </p>
      ) : (
        <div className="bg-white dark:bg-gray-800 rounded shadow divide-y dark:divide-gray-700">
          {data.items.map(it => (
            <div key={it.tcgplayer_id} className="p-3 grid md:grid-cols-[1fr_1.4fr_auto] gap-3 items-start">
              <div className="flex gap-2">
                {it.image && <img src={it.image} alt="" className="w-12 rounded" loading="lazy" />}
                <div className="text-sm">
                  <div className="font-medium">{it.name}</div>
                  <div className="text-xs text-gray-500">{it.set_name ?? `Grupo ${it.group_id} (sin set en el catálogo)`}{it.number ? ` · #${it.number}` : ''}{it.rarity ? ` · ${it.rarity}` : ''}</div>
                  <a href={it.tcgplayer_url} target="_blank" rel="noreferrer" className="text-xs text-indigo-600">TCGplayer {it.tcgplayer_id} ↗</a>
                </div>
              </div>
              <div>
                {it.status === 'open' ? <Pick item={it} onDone={load} />
                  : it.status === 'matched' ? <div className="text-sm">Emparejada con <a className="text-indigo-600" href={`/tienda/catalogo?q=${encodeURIComponent(it.card_id ?? '')}`}>{it.card_id}</a>{it.etched ? ' (etched)' : ''} <span className="text-xs text-gray-500">· {it.decided_by}</span></div>
                    : <div className="text-sm text-gray-500">Ignorada · {it.decided_by}</div>}
              </div>
              <div className="flex gap-2">
                {it.status === 'open'
                  ? <button onClick={() => setRow(it, 'ignored')} className="px-2 py-1 rounded border dark:border-gray-600 text-xs">Ignorar</button>
                  : <button onClick={() => setRow(it, 'open')} className="px-2 py-1 rounded border dark:border-gray-600 text-xs">{it.status === 'matched' ? 'Deshacer' : 'Volver a pendientes'}</button>}
              </div>
            </div>
          ))}
        </div>
      )}
      {pages > 1 && (
        <div className="flex gap-2 items-center text-sm">
          <button disabled={page <= 1} onClick={() => setPage(p => p - 1)} className="px-2 py-1 rounded border dark:border-gray-600 disabled:opacity-40">←</button>
          <span>{page} / {pages} · {n(data?.total ?? 0)}</span>
          <button disabled={page >= pages} onClick={() => setPage(p => p + 1)} className="px-2 py-1 rounded border dark:border-gray-600 disabled:opacity-40">→</button>
        </div>
      )}
    </div>
  )
}
