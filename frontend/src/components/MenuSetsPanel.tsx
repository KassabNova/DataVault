// E16: the TCG menu picks each game's 3 newest main sets by itself. Here the owner can pin a set the rule skips
// (e.g. a Commander set) or hide one the store doesn't carry. A new release needs nothing.
import { useEffect, useState } from 'react'
import { api } from '../services/api'
import { useToast } from './Toast'
import { errorText } from '../pages/pos/util'

interface Pick { set_id: string; name: string; code: string; released_at: string; badge: string | null }
interface GameRow { game_id: string; picks: Pick[]; pin: string[]; hide: string[]; recent: { set_id: string; name: string; code: string; released_at: string }[] }

const BADGE: Record<string, string> = { preventa: 'Preventa', nuevo: 'Nuevo' }

export default function MenuSetsPanel() {
  const toast = useToast()
  const [rows, setRows] = useState<GameRow[] | null>(null)
  const load = () => api.get('/admin/menu-sets').then(r => setRows(r.data.games)).catch(() => setRows([]))
  useEffect(() => { load() }, [])
  const save = async (g: GameRow, pin: string[], hide: string[]) => {
    try { await api.put(`/admin/menu-sets/${g.game_id}`, { pin, hide }); load() } catch (e) { toast(errorText(e), 'error') }
  }
  if (!rows) return <p className="text-sm text-gray-500">Cargando…</p>
  return (
    <div className="space-y-4">
      <p className="text-sm text-gray-500">Cada juego muestra sus 3 sets principales más nuevos (100+ cartas, con sellado, sin fichas, promos, Commander, bundles…). Un set que sale en los próximos días aparece como «Preventa» si hay sellado en existencia. Fija o esconde sets solo si la regla se equivoca.</p>
      {rows.map(g => (
        <div key={g.game_id} className="border dark:border-gray-700 rounded p-4 bg-white dark:bg-gray-800">
          <div className="font-medium mb-2">{g.game_id}</div>
          <ul className="text-sm mb-3">{g.picks.map(p => (
            <li key={p.set_id} className="flex items-center gap-2 py-0.5">
              <span>{p.name}</span><span className="text-xs text-gray-500">{p.code.toUpperCase()} · {p.released_at}</span>
              {p.badge && <span className="text-[10px] uppercase bg-indigo-600 text-white px-1">{BADGE[p.badge]}</span>}
              {g.pin.includes(p.set_id) && <span className="text-[10px] uppercase text-amber-500">fijado</span>}
              <button onClick={() => save(g, g.pin.filter(x => x !== p.set_id), [...g.hide, p.set_id])} className="ml-auto text-xs text-red-400">Ocultar</button>
            </li>))}
            {g.picks.length === 0 && <li className="text-gray-500">Ningún set cumple la regla.</li>}
          </ul>
          <div className="flex flex-wrap items-center gap-2 text-sm">
            <select defaultValue="" onChange={e => { if (e.target.value) save(g, [...g.pin, e.target.value].slice(-3), g.hide.filter(x => x !== e.target.value)) }}
              className="border dark:border-gray-700 dark:bg-gray-900 rounded px-2 py-1.5 text-sm">
              <option value="">Fijar un set…</option>
              {g.recent.filter(s => !g.pin.includes(s.set_id)).map(s => <option key={s.set_id} value={s.set_id}>{s.name} ({s.released_at})</option>)}
            </select>
            {g.pin.length > 0 && <button onClick={() => save(g, [], g.hide)} className="text-xs text-indigo-500">Quitar fijados</button>}
            {g.hide.length > 0 && <button onClick={() => save(g, g.pin, [])} className="text-xs text-indigo-500">Mostrar {g.hide.length} ocultos</button>}
          </div>
        </div>
      ))}
    </div>
  )
}
