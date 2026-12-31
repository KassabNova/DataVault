import { useState, useEffect, useRef } from 'react'
import { api } from '../services/api'
import { formatMXN } from '../services/money'
import { useGames } from '../services/games'
import { gameStyle } from '../components/shop/data'

interface InStore { sku_id: number; condition: string; finish: string; language: string; shelf_price_cents: number; sellable: number }
interface KioskCard {
  id: string; name: string; set_id: string; collector_number: string; image_url: string | null; rarity: string | null
  treatment?: string | null; print_group?: string | null; in_store?: unknown[]
}
interface Lookup { in_store: InStore[]; store: { buy_price: number | null } }

/** "mtg:ecc" → "ECC": the set code a player reads on the card. */
const setCode = (id: string | null | undefined) => (id ?? '').split(':').pop()!.toUpperCase()

export default function Kiosk() {
  const [query, setQuery] = useState('')
  const [game, setGame] = useState('')
  const games = useGames()
  const [results, setResults] = useState<any[]>([])
  const [selected, setSelected] = useState<any>(null)
  const [price, setPrice] = useState<Lookup | null>(null)
  const [printings, setPrintings] = useState<{ group: string; items: KioskCard[]; total: number } | null>(null)

  useEffect(() => {
    if (query.length < 2) { setResults([]); return }
    const t = setTimeout(async () => {
      const { data } = await api.get('/public/catalog/search', { params: { q: query, per_page: 24, game: game || undefined } })
      setResults(data)
    }, 300)
    return () => clearTimeout(t)
  }, [query, game])

  const selectCard = async (card: any) => {
    setSelected(card); setPrice(null)
    // E11: other printings are the same card in other sets (print group), not the other search results
    if (!printings || !card.print_group || printings.group !== card.print_group) {
      setPrintings(null)
      api.get('/public/catalog/printings', { params: { card_id: card.id } })
        .then(r => setPrintings({ group: card.print_group ?? card.id, items: r.data.items, total: r.data.total }))
        .catch(() => setPrintings({ group: card.print_group ?? card.id, items: [card], total: 1 }))
    }
    try { const { data } = await api.get<Lookup>('/public/catalog/prices/lookup', { params: { card_id: card.id } }); setPrice(data) } catch { setPrice({ in_store: [], store: { buy_price: null } }) }
  }

  const reset = () => { setSelected(null); setPrice(null); setPrintings(null); setQuery(''); setResults([]); setGame('') }
  const back = () => { setSelected(null); setPrice(null) }   // keep the search and its results

  // Unattended kiosk: after 90 s without a touch, go back to the start for the next customer.
  const idle = useRef<number | undefined>(undefined)
  useEffect(() => {
    if (!selected && !query) return
    const arm = () => { window.clearTimeout(idle.current); idle.current = window.setTimeout(reset, 90_000) }
    arm()
    window.addEventListener('pointerdown', arm); window.addEventListener('keydown', arm)
    return () => { window.clearTimeout(idle.current); window.removeEventListener('pointerdown', arm); window.removeEventListener('keydown', arm) }
  }, [selected, query])

  // Fullscreen on click
  const goFullscreen = () => document.documentElement.requestFullscreen?.()

  if (selected) {
    return (
      <div className="min-h-screen bg-gray-950 text-white flex flex-col items-center justify-center p-8">
        <div className="w-full max-w-3xl flex gap-3 mb-8">
          {results.length > 1 && <button onClick={back} className="bg-gray-800 hover:bg-gray-700 rounded-lg px-5 py-3 text-lg">← Volver a los resultados</button>}
          <button onClick={reset} className="ml-auto border border-gray-700 hover:border-indigo-500 rounded-lg px-5 py-3 text-lg">Nueva búsqueda</button>
        </div>
        <div className="flex gap-8 items-center max-w-3xl">
          {selected.image_url && <img src={selected.image_url} className="w-64 rounded-lg shadow-2xl" />}
          <div>
            <h1 className="text-3xl font-bold mb-2">{selected.name}</h1>
            <p className="text-gray-400 mb-4">{[setCode(selected.set_id), `#${selected.collector_number}`, selected.treatment, selected.rarity].filter(Boolean).join(' · ')}</p>
            {price === null ? <p className="text-gray-500 text-lg">Buscando precio…</p> : price.in_store?.length ? (
              <div className="space-y-2">
                <div className="text-5xl font-bold text-green-400">{formatMXN(price.in_store[0].shelf_price_cents)}</div>
                <p className="text-gray-400 text-sm">En tienda · IVA incluido</p>
                <ul className="mt-3 space-y-1">
                  {price.in_store.map(s => (
                    <li key={s.sku_id} className="flex justify-between gap-6 text-lg">
                      <span>{s.condition}{s.finish !== 'normal' && ` · ${s.finish}`} · {s.language.toUpperCase()} <span className="text-gray-500 text-sm">({s.sellable} disp.)</span></span>
                      <span className="font-semibold">{formatMXN(s.shelf_price_cents)}</span>
                    </li>
                  ))}
                </ul>
              </div>
            ) : (
              <p className="text-gray-400 text-lg">No la tenemos en este momento. Pregunta en mostrador.</p>
            )}
            {price?.store?.buy_price && <div className="text-xl text-blue-400 mt-4">${price.store.buy_price} MXN <span className="text-sm text-gray-500">te la compramos (aprox.)</span></div>}
          </div>
        </div>
        {printings && printings.items.length > 1 && (
          <div className="w-full max-w-3xl mt-10">
            <p className="text-gray-500 text-sm mb-2">Otras impresiones de esta carta ({printings.total}):</p>
            <div className="flex gap-2 overflow-x-auto pb-2">
              {printings.items.map(card => (
                <button key={card.id} onClick={() => selectCard(card)} aria-current={card.id === selected.id}
                  className={`shrink-0 w-24 rounded-lg overflow-hidden border-2 transition ${card.id === selected.id ? 'border-indigo-500' : 'border-gray-800 hover:border-gray-600'}`}>
                  {card.image_url ? <img src={card.image_url} className="w-full" loading="lazy" /> : <div className="aspect-[2.5/3.5] bg-gray-800 text-[10px] text-gray-400 p-1">{card.name}</div>}
                  <div className="text-[10px] text-gray-400 py-1 truncate px-1">{setCode(card.set_id)} #{card.collector_number}</div>
                  {(card.in_store?.length ?? 0) > 0 && <div className="text-[10px] text-green-400 pb-1">en tienda</div>}
                </button>
              ))}
            </div>
          </div>
        )}
      </div>
    )
  }

  return (
    <div className="min-h-screen bg-gray-950 text-white flex flex-col items-center p-8">
      <div className="w-full max-w-2xl">
        <div className="text-center mb-8">
          <h1 className="text-4xl font-bold mb-2" onClick={goFullscreen}>🃏 Consulta de Precios</h1>
          <p className="text-gray-500">Busca una carta para ver su precio</p>
        </div>

        <input
          autoFocus
          placeholder="Nombre de la carta..."
          value={query}
          onChange={e => setQuery(e.target.value)}
          className="w-full bg-gray-800 border border-gray-700 rounded-lg px-4 py-3 text-lg mb-3 focus:border-indigo-500 outline-none"
        />
        <div className="flex flex-wrap gap-2 mb-6">
          <button onClick={() => setGame('')} className={`px-4 py-2 rounded-lg text-base border ${!game ? 'bg-indigo-600 border-indigo-600' : 'border-gray-700'}`}>Todos los juegos</button>
          {games.map(g => (
            <button key={g.id} onClick={() => setGame(g.id)} className={`px-4 py-2 rounded-lg text-base border ${game === g.id ? 'bg-indigo-600 border-indigo-600' : 'border-gray-700'}`}
              style={game === g.id ? {} : { borderLeftColor: gameStyle(g.id).accent, borderLeftWidth: 4 }}>{g.label}</button>
          ))}
        </div>

        <div className="grid grid-cols-3 sm:grid-cols-4 gap-3">
          {results.map(card => (
            <button key={card.id} onClick={() => selectCard(card)} className="rounded-lg overflow-hidden border border-gray-800 hover:border-indigo-500 transition">
              {card.image_url ? (
                <img src={card.image_url} className="w-full" loading="lazy" />
              ) : (
                <div className="aspect-[2.5/3.5] bg-gray-800 flex items-center justify-center text-xs text-gray-500">{card.name}</div>
              )}
              <div className="text-xs text-gray-400 py-1 truncate px-1">
                {!game && <span style={{ color: gameStyle(card.game_id).accent }}>{gameStyle(card.game_id).short} · </span>}{setCode(card.set_id)} #{card.collector_number}</div>
            </button>
          ))}
        </div>
        {query.length >= 2 && results.length === 0 && <p className="text-center text-gray-500 mt-6">Sin resultados{game ? ' en este juego' : ''}.</p>}
      </div>
    </div>
  )
}
