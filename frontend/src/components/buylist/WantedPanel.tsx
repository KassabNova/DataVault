// E14 R4 «Buscamos»: cards or sets the store wants, with a bonus on the offer and an optional wanted quantity.
// Shown first on /vende; the bonus applies online and at the counter. Owner edits, staff read.
import { useEffect, useState } from 'react'
import { api } from '../../services/api'
import { useSession } from '../../app/session'
import { useToast } from '../Toast'
import { errorText } from '../../pages/pos/util'

interface Wanted { id: number; card_id: string | null; set_id: string | null; name: string | null; set_code: string | null; number: string | null
  bonus_pct: number; full_market: boolean; wanted_qty: number | null; note: string | null }
interface Hit { id: string; name: string; set_id: string; collector_number: string }

const field = 'bg-gray-50 dark:bg-gray-900 border dark:border-gray-700 rounded px-2 py-1.5 text-sm'

export default function WantedPanel() {
  const toast = useToast()
  const { isOwner } = useSession()
  const [rows, setRows] = useState<Wanted[]>([])
  const [q, setQ] = useState('')
  const [hits, setHits] = useState<Hit[]>([])
  const [pick, setPick] = useState<{ card_id?: string; set_id?: string; label: string } | null>(null)
  const [bonus, setBonus] = useState('10')
  const [full, setFull] = useState(false)
  const [qty, setQty] = useState('')
  const [note, setNote] = useState('')
  const load = () => api.get<Wanted[]>('/buylist/wanted').then(r => setRows(r.data)).catch(() => {})
  useEffect(() => { load() }, [])
  useEffect(() => {
    const t = setTimeout(() => {
      if (pick || q.trim().length < 2) { setHits([]); return }
      api.get<Hit[]>('/cards/search', { params: { q: q.trim(), per_page: 8 } }).then(r => setHits(r.data)).catch(() => setHits([]))
    }, 250)
    return () => clearTimeout(t)
  }, [q, pick])
  const save = async () => {
    if (!pick) return
    try {
      await api.post('/buylist/wanted', { card_id: pick.card_id, set_id: pick.set_id, bonus_pct: full ? 0 : Number(bonus) || 0, full_market: full, wanted_qty: qty ? Number(qty) : null, note: note || null })
      setPick(null); setQ(''); setQty(''); setNote(''); setFull(false); load()
    } catch (e) { toast(errorText(e), 'error') }
  }
  const remove = async (id: number) => { try { await api.delete(`/buylist/wanted/${id}`); load() } catch (e) { toast(errorText(e), 'error') } }
  return (
    <div className="space-y-3 text-sm">
      <p className="text-gray-500">Aparecen primero en /vende con la etiqueta «Buscamos». «Precio completo» paga el 100 % del precio de mercado (según condición) y el crédito es igual al efectivo. El bono sube la oferta normal. Los dos aplican en línea y en mostrador; la cantidad limita cuántas copias trae una cotización.</p>
      {isOwner && (
        <div className="space-y-2 border dark:border-gray-700 rounded p-3">
          {pick ? (
            <div className="flex flex-wrap items-center gap-2">
              <span className="font-medium">{pick.label}</span><button onClick={() => setPick(null)} className="text-xs text-gray-500">cambiar</button>
              <label className="flex items-center gap-1"><input type="checkbox" checked={full} onChange={e => setFull(e.target.checked)} />Precio completo</label>
              {!full && <label>Bono <input value={bonus} onChange={e => setBonus(e.target.value)} className={`${field} w-16`} inputMode="numeric" /> %</label>}
              <label>Cantidad <input value={qty} onChange={e => setQty(e.target.value)} className={`${field} w-16`} inputMode="numeric" placeholder="—" /></label>
              <input value={note} onChange={e => setNote(e.target.value)} className={`${field} flex-1`} placeholder="Nota (opcional)" />
              <button onClick={save} className="bg-indigo-600 text-white rounded px-3 py-1.5">Guardar</button>
            </div>
          ) : (
            <>
              <input value={q} onChange={e => setQ(e.target.value)} placeholder="Busca una carta para agregar" className={`${field} w-full`} />
              {hits.map(h => (
                <div key={h.id} className="flex gap-3 items-center">
                  <button onClick={() => setPick({ card_id: h.id, label: `${h.name} · ${h.set_id.split(':')[1]?.toUpperCase()} ${h.collector_number}` })} className="text-left hover:text-indigo-400">
                    {h.name} <span className="text-gray-500">· {h.set_id.split(':')[1]?.toUpperCase()} {h.collector_number}</span></button>
                  <button onClick={() => setPick({ set_id: h.set_id, label: `Todo el set ${h.set_id.split(':')[1]?.toUpperCase()}` })} className="text-xs text-gray-500 hover:text-indigo-400">todo el set</button>
                </div>
              ))}
            </>
          )}
        </div>
      )}
      {rows.length === 0 ? <p className="text-gray-500">Nada en «Buscamos».</p> : (
        <table className="w-full">
          <thead><tr className="text-xs text-gray-500 text-left"><th>Carta o set</th><th className="text-right px-3">Bono</th><th className="text-right px-3">Cantidad</th><th className="px-3">Nota</th><th /></tr></thead>
          <tbody>{rows.map(w => (
            <tr key={w.id} className="border-t dark:border-gray-700">
              <td className="py-1.5">{w.card_id ? `${w.name} · ${w.set_code?.toUpperCase()} ${w.number}` : `Set: ${w.name}`}</td>
              <td className="text-right px-3 whitespace-nowrap">{w.full_market ? 'Precio completo' : `+${w.bonus_pct} %`}</td><td className="text-right px-3">{w.wanted_qty ?? '—'}</td><td className="text-gray-500 px-3">{w.note}</td>
              <td className="text-right">{isOwner && <button onClick={() => remove(w.id)} className="text-xs text-red-400">Quitar</button>}</td>
            </tr>))}</tbody>
        </table>
      )}
    </div>
  )
}
