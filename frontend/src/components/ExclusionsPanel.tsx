// "No compramos" list (E6 R2.8): games or single cards the store isn't buying.
// They get a $0 offer with the reason on the Compras page. Owner edits.
import { useEffect, useState } from 'react'
import { api } from '../services/api'
import { useGames } from '../services/games'
import { useSession } from '../app/session'
import { useToast } from './Toast'
import { errorText } from '../pages/pos/util'

interface Exclusion { id: number; game_id: string | null; card_id: string | null; card_name: string | null; reason: string }
interface Hit { id: string; name: string; set_id: string; collector_number: string; image_url: string | null }

const field = 'bg-gray-50 dark:bg-gray-900 border dark:border-gray-700 rounded px-3 py-2 text-sm'
const REASONS = ['Tenemos demasiadas', 'No se vende en tienda', 'Precio muy inestable', 'Solo compramos en paquete']

export default function ExclusionsPanel() {
  const toast = useToast()
  const games = useGames()
  const { isOwner } = useSession()
  const [rows, setRows] = useState<Exclusion[]>([])
  const [kind, setKind] = useState<'card' | 'game'>('card')
  const [game, setGame] = useState('')
  const [q, setQ] = useState('')
  const [hits, setHits] = useState<Hit[]>([])
  const [card, setCard] = useState<Hit | null>(null)
  const [reason, setReason] = useState('')

  const load = () => api.get<Exclusion[]>('/buylist/exclusions').then(r => setRows(r.data)).catch(() => {})
  useEffect(() => { load() }, [])
  useEffect(() => {
    const t = setTimeout(() => {
      if (kind !== 'card' || card || q.trim().length < 2) { setHits([]); return }
      api.get<Hit[]>('/cards/search', { params: { q: q.trim(), per_page: 8 } }).then(r => setHits(r.data)).catch(() => setHits([]))
    }, 250)
    return () => clearTimeout(t)
  }, [q, kind, card])

  const gameName = (id: string | null) => games.find(g => g.id === id)?.label ?? id ?? ''
  const add = async () => {
    try {
      await api.post('/buylist/exclusions', kind === 'card' ? { card_id: card?.id, reason } : { game_id: game, reason })
      toast(`Agregado: ${kind === 'card' ? card?.name : gameName(game)} ya no se compra`)
      setCard(null); setQ(''); setReason(''); load()
    } catch (e) { toast(errorText(e), 'error') }
  }
  const remove = async (x: Exclusion) => {
    try { await api.delete(`/buylist/exclusions/${x.id}`); toast(`${x.card_name ?? gameName(x.game_id)} se vuelve a comprar`); load() }
    catch (e) { toast(errorText(e), 'error') }
  }
  const ready = reason.trim().length >= 2 && (kind === 'card' ? Boolean(card) : Boolean(game))

  return (
    <div className="border dark:border-gray-700 rounded p-4 bg-white dark:bg-gray-800">
      <h3 className="font-medium mb-1">No compramos</h3>
      <p className="text-xs text-gray-500 mb-3">En Compras estas cartas salen con oferta de $0 y el motivo. Una carta en la lista gana sobre su juego.</p>
      {isOwner && (
        <div className="space-y-2 mb-4">
          <div className="flex gap-2">
            {(['card', 'game'] as const).map(k => (
              <button key={k} onClick={() => setKind(k)} className={`px-3 py-1.5 rounded text-sm border dark:border-gray-700 ${kind === k ? 'bg-indigo-600 border-indigo-600 text-white' : ''}`}>
                {k === 'card' ? 'Una carta' : 'Un juego completo'}
              </button>
            ))}
          </div>
          {kind === 'card' ? (
            card ? (
              <div className="flex items-center gap-2 text-sm">
                {card.image_url && <img src={card.image_url} alt="" className="w-8 rounded" />}
                <span>{card.name} <span className="text-gray-500">{card.set_id.split(':')[1]?.toUpperCase()} {card.collector_number}</span></span>
                <button onClick={() => setCard(null)} className="text-xs text-indigo-400 hover:underline">cambiar</button>
              </div>
            ) : (
              <div>
                <input value={q} onChange={e => setQ(e.target.value)} placeholder="Busca la carta" className={`${field} w-full`} />
                {hits.length > 0 && (
                  <div className="border dark:border-gray-700 rounded mt-1 divide-y dark:divide-gray-700">
                    {hits.map(h => (
                      <button key={h.id} onClick={() => setCard(h)} className="w-full text-left px-3 py-1.5 text-sm hover:bg-gray-50">
                        {h.name} <span className="text-xs text-gray-500">{h.set_id.split(':')[1]?.toUpperCase()} {h.collector_number}</span>
                      </button>
                    ))}
                  </div>
                )}
              </div>
            )
          ) : (
            <select value={game} onChange={e => setGame(e.target.value)} className={`${field} w-full`}>
              <option value="">Elige un juego</option>{games.map(g => <option key={g.id} value={g.id}>{g.label}</option>)}
            </select>
          )}
          <input value={reason} onChange={e => setReason(e.target.value)} list="s7-exclusion-reasons" placeholder="Motivo (lo ve el personal en Compras)" className={`${field} w-full`} />
          <datalist id="s7-exclusion-reasons">{REASONS.map(r => <option key={r} value={r} />)}</datalist>
          <button disabled={!ready} onClick={add} className="bg-indigo-600 hover:bg-indigo-700 text-white font-semibold rounded px-4 py-2 text-sm disabled:opacity-40">Agregar a la lista</button>
        </div>
      )}
      {rows.length === 0 ? <p className="text-sm text-gray-500">La lista está vacía: se compra todo con su oferta normal.</p> : (
        <ul className="divide-y dark:divide-gray-700 text-sm">
          {rows.map(x => (
            <li key={x.id} className="flex items-center gap-3 py-2">
              <span className="text-xs px-1.5 py-0.5 rounded bg-gray-500/20">{x.card_id ? 'Carta' : 'Juego'}</span>
              <span className="flex-1">{x.card_name ?? gameName(x.game_id)} <span className="text-gray-500">· {x.reason}</span></span>
              {isOwner && <button onClick={() => remove(x)} className="text-xs text-red-400 hover:underline">Quitar</button>}
            </li>
          ))}
        </ul>
      )}
      {!isOwner && <p className="text-xs text-gray-500 mt-2">Solo el dueño puede cambiar la lista.</p>}
    </div>
  )
}
