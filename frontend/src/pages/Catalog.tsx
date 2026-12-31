import { useState, useEffect, useCallback } from 'react'
import { useTranslation } from 'react-i18next'
import { api } from '../services/api'
import { finishLabel, formatMXN } from '../services/money'
import type { EffectivePrice } from '../services/money'
import { Price, PriceChange } from '../components/PriceChange'
import CardImage from '../components/CardImage'
import { useGames } from '../services/games'

interface CardItem {
  id: string; name: string; game_id: string; set_id: string
  rarity: string | null; collector_number: string; image_url: string | null; card_type: string | null
  prices: EffectivePrice[]
  in_store?: InStore[]
}
interface InStore { sku_id: number; code: string; condition: string | null; finish: string | null; language: string | null; shelf_price_cents: number; sellable: number }
interface SetItem { id: string; name: string; abbreviation: string | null; published_on: string | null; cards: number; sealed: number }
interface SealedItem {
  id: string; tcgplayer_id: number; name: string; set_id: string | null; product_type: string
  upc: string | null; image_url: string | null; price: EffectivePrice | null; in_store?: InStore[]
}
interface PriceRow {
  finish: string; label: string | null; source: string; stale: boolean; data_date: string | null
  mxn_cents: Record<'low' | 'mid' | 'high' | 'market', number | null>
  prev_mxn_cents: Record<'low' | 'mid' | 'high' | 'market', number | null>
}

const SEALED_TYPES: Record<string, string> = {
  pack: 'Sobres', box: 'Cajas / displays', case: 'Cases', bundle: 'Bundles', deck: 'Decks',
  event_kit: 'Kits de evento', other: 'Otros', unclassified: 'Sin clasificar',
}
const PER_PAGE = 48

function pctChange(now: number | null, prev: number | null) {
  if (!now || !prev) return null
  return ((now - prev) * 100) / prev
}

function PriceLine({ p, big = false }: { p: EffectivePrice; big?: boolean }) {
  return (
    <div className="flex items-baseline justify-between gap-1">
      <span className={`text-[11px] ${p.finish === 'foil' ? 'text-amber-600 dark:text-amber-400' : 'text-gray-500 dark:text-gray-400'}`}>
        {p.finish === 'foil' ? '✦ Foil' : 'Normal'}{p.basis === 'mid' && <span title="Sin precio de mercado; se usa el precio medio de los listados"> · mid</span>}
      </span>
      <span className={`${big ? 'text-lg' : 'text-base'} font-bold tabular-nums`}>{formatMXN(p.mxn_cents, { round: p.mxn_cents >= 10000 })}</span>
    </div>
  )
}

/** Our tax-included shelf price when we have it in stock (E1 R4.2). */
function InStoreLine({ stock }: { stock?: InStore[] }) {
  if (!stock?.length) return null
  const units = stock.reduce((n, s) => n + s.sellable, 0)
  return (
    <div className="flex items-baseline justify-between gap-1 text-green-600 dark:text-green-400">
      <span className="text-[11px]">En tienda · {units}</span>
      <span className="text-sm font-bold tabular-nums">{formatMXN(stock[0].shelf_price_cents)}</span>
    </div>
  )
}

function CardTile({ card, onOpen }: { card: CardItem; onOpen: () => void }) {
  const prices = card.prices ?? []
  const main = prices.find(p => p.finish === 'normal') ?? prices[0]
  return (
    <button onClick={onOpen} title={card.name}
      className="group flex flex-col text-left rounded-lg overflow-hidden border dark:border-gray-700 bg-white dark:bg-gray-800 hover:border-indigo-400 hover:shadow-lg transition">
      <div className="p-1.5 pb-0"><CardImage src={card.image_url} game={card.game_id} name={card.name} className="w-full rounded" /></div>
      <div className="p-2 flex flex-col gap-0.5 flex-1">
        <div className="text-xs font-medium leading-tight line-clamp-2 min-h-[2rem]">{card.name}</div>
        <div className="text-[10px] text-gray-400 truncate">{card.collector_number}{card.rarity ? ` · ${card.rarity}` : ''}</div>
        <div className="mt-auto pt-1 border-t dark:border-gray-700 space-y-0.5">
          {prices.length === 0 && <div className="text-xs text-gray-400 py-1">Sin precio</div>}
          {prices.map(p => <PriceLine key={p.finish} p={p} big={p === main} />)}
          {main?.change_pct ? <div className="text-right text-[10px]"><PriceChange pct={main.change_pct} /></div> : null}
          <InStoreLine stock={card.in_store} />
        </div>
      </div>
    </button>
  )
}

function CardList({ cards, onOpen }: { cards: CardItem[]; onOpen: (c: CardItem) => void }) {
  const price = (c: CardItem, f: string) => c.prices?.find(p => p.finish === f)
  return (
    <div className="overflow-x-auto rounded-lg border dark:border-gray-700 bg-white dark:bg-gray-800">
      <table className="w-full text-sm">
        <thead className="bg-gray-50 dark:bg-gray-900 text-xs text-gray-500">
          <tr>
            <th className="w-12"></th><th className="text-left p-2">Carta</th><th className="text-left p-2">Set · #</th>
            <th className="text-left p-2">Rareza</th><th className="text-right p-2">Normal</th><th className="text-right p-2">✦ Foil</th>
            <th className="text-right p-2">Cambio</th>
          </tr>
        </thead>
        <tbody>
          {cards.map(c => {
            const n = price(c, 'normal'), f = price(c, 'foil')
            const main = n ?? f
            return (
              <tr key={c.id} onClick={() => onOpen(c)} className="border-t dark:border-gray-700 hover:bg-indigo-50 dark:hover:bg-indigo-950 cursor-pointer">
                <td className="p-1"><div className="w-9"><CardImage src={c.image_url} game={c.game_id} className="w-9 rounded" /></div></td>
                <td className="p-2 font-medium">{c.name}</td>
                <td className="p-2 text-gray-500 whitespace-nowrap">{c.set_id.split(':')[1]} · {c.collector_number}</td>
                <td className="p-2 text-gray-500">{c.rarity}</td>
                <td className="p-2 text-right font-bold tabular-nums whitespace-nowrap">{n ? formatMXN(n.mxn_cents) : '—'}{n?.basis === 'mid' && <span className="text-[10px] font-normal text-gray-400"> mid</span>}</td>
                <td className="p-2 text-right font-bold tabular-nums whitespace-nowrap text-amber-600 dark:text-amber-400">{f ? formatMXN(f.mxn_cents) : '—'}{f?.basis === 'mid' && <span className="text-[10px] font-normal text-gray-400"> mid</span>}</td>
                <td className="p-2 text-right text-xs"><PriceChange pct={main?.change_pct} /></td>
              </tr>
            )
          })}
        </tbody>
      </table>
    </div>
  )
}

function CardDetail({ card, onClose }: { card: CardItem; onClose: () => void }) {
  const { t } = useTranslation()
  const [rows, setRows] = useState<PriceRow[] | null>(null)
  const [rate, setRate] = useState<string>('')
  const [store, setStore] = useState<any>(null)

  useEffect(() => {
    api.get(`/cards/${card.id}/prices`).then(r => { setRows(r.data.rows); setRate(r.data.usd_to_mxn) }).catch(() => setRows([]))
    api.get('/prices/lookup', { params: { card_id: card.id } }).then(r => setStore(r.data.store)).catch(() => setStore({}))
  }, [card.id])

  return (
    <div className="fixed inset-0 bg-black/40 flex items-center justify-center z-50 p-4" onClick={onClose}>
      <div className="bg-white dark:bg-gray-800 rounded-lg shadow-xl max-w-2xl w-full p-6 max-h-[90vh] overflow-y-auto" onClick={e => e.stopPropagation()}>
        <div className="flex gap-4 flex-col sm:flex-row">
          <div className="w-48 shrink-0 self-start"><CardImage src={card.image_url?.replace('_200w.', '_400w.').replace('/images/variants/thumb/', '/images/variants/normal/')} game={card.game_id} name={card.name} className="w-48 rounded" /></div>
          <div className="flex-1 min-w-0">
            <h2 className="text-lg font-bold">{card.name}</h2>
            <p className="text-sm text-gray-500">{card.set_id} · #{card.collector_number}</p>
            <p className="text-sm text-gray-500 mb-3">{card.rarity} · {card.card_type}</p>

            <h3 className="text-xs font-semibold text-gray-500 uppercase mb-1">TCGplayer (MXN)</h3>
            {rows === null && <div className="h-16 bg-gray-100 dark:bg-gray-700 rounded animate-pulse" />}
            {rows && rows.length === 0 && <p className="text-xs text-gray-400">{t('catalog.no_price')}</p>}
            {rows && rows.length > 0 && (
              <table className="w-full text-sm mb-1">
                <thead>
                  <tr className="text-[11px] text-gray-400 text-right">
                    <th className="text-left font-normal"></th><th className="font-normal">Low</th>
                    <th className="font-normal">Mid</th><th className="font-normal">High</th><th className="font-normal">Market</th>
                  </tr>
                </thead>
                <tbody>
                  {rows.map(r => (
                    <tr key={`${r.finish}-${r.source}`} className="text-right border-t dark:border-gray-700">
                      <td className="text-left py-1">
                        {finishLabel(r)}{r.source !== 'tcgcsv' && <span className="text-[10px] text-gray-400"> · {r.source}</span>}
                        {r.stale && <span className="ml-1 text-[10px] text-amber-600" title={`Datos de ${r.data_date}`}>desactualizado</span>}
                      </td>
                      <td><Price cents={r.mxn_cents.low} /></td>
                      <td><Price cents={r.mxn_cents.mid} /></td>
                      <td><Price cents={r.mxn_cents.high} /></td>
                      <td className="font-semibold">
                        <Price cents={r.mxn_cents.market} />
                        <div className="text-[10px] font-normal"><PriceChange pct={pctChange(r.mxn_cents.market, r.prev_mxn_cents.market)} /></div>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            )}
            {rate && <p className="text-[10px] text-gray-400 mb-3">Tipo de cambio: ${rate} MXN/USD · datos del {rows?.[0]?.data_date ?? '—'}</p>}

            <h3 className="text-xs font-semibold text-gray-500 uppercase mb-1">En tienda (IVA incluido)</h3>
            {card.in_store?.length ? (
              <table className="w-full text-sm mb-3">
                <tbody>
                  {card.in_store.map(s => (
                    <tr key={s.sku_id} className="border-t dark:border-gray-700">
                      <td className="py-1">{s.condition}{s.finish && s.finish !== 'normal' && ` · ${s.finish}`} · {s.language?.toUpperCase()} <span className="text-xs text-gray-400">{s.code}</span></td>
                      <td className="text-right text-gray-500">{s.sellable} disp.</td>
                      <td className="text-right font-semibold">{formatMXN(s.shelf_price_cents)}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            ) : <p className="text-xs text-gray-400 mb-3">Sin existencia.</p>}

            {store?.market_price && (
              <div className="bg-gray-50 dark:bg-gray-700 rounded p-3 space-y-1 text-sm">
                <div className="flex justify-between"><span>{t('catalog.sell')}</span><span className="font-medium text-green-600">${store.sell_price} MXN</span></div>
                <div className="flex justify-between"><span>{t('catalog.buy')}</span><span className="font-medium text-blue-600">${store.buy_price} MXN</span></div>
              </div>
            )}
          </div>
        </div>
        <button onClick={onClose} className="mt-4 w-full text-center text-sm text-gray-500 hover:text-gray-700">{t('add_modal.cancel')}</button>
      </div>
    </div>
  )
}

function SealedGrid({ game, sets }: { game: string; sets: SetItem[] }) {
  const [setId, setSetId] = useState('')
  const [kind, setKind] = useState('')
  const [q, setQ] = useState('')
  const [types, setTypes] = useState<{ product_type: string; count: number }[]>([])
  const [items, setItems] = useState<SealedItem[] | null>(null)
  const [page, setPage] = useState(1)

  useEffect(() => { setSetId(''); setKind(''); setPage(1) }, [game])
  useEffect(() => { api.get('/catalog-products/types', { params: { game } }).then(r => setTypes(r.data)).catch(() => setTypes([])) }, [game])
  useEffect(() => {
    setItems(null)
    const timer = setTimeout(() => {
      api.get('/catalog-products', { params: { game, page, per_page: PER_PAGE, ...(setId && { set_id: setId }), ...(kind && { product_type: kind }), ...(q && { q }) } })
        .then(r => setItems(r.data)).catch(() => setItems([]))
    }, 250)
    return () => clearTimeout(timer)
  }, [game, setId, kind, q, page])

  return (
    <>
      <div className="flex gap-2 mb-3 flex-wrap items-center">
        <input placeholder="Buscar producto sellado..." value={q} onChange={e => { setQ(e.target.value); setPage(1) }}
          className="border dark:border-gray-700 dark:bg-gray-800 rounded px-3 py-1.5 text-sm w-64" />
        <select value={setId} onChange={e => { setSetId(e.target.value); setPage(1) }}
          className="border dark:border-gray-700 dark:bg-gray-800 rounded px-2 py-1.5 text-sm">
          <option value="">Todos los sets</option>
          {sets.filter(s => s.sealed > 0).map(s => <option key={s.id} value={s.id}>{s.name} ({s.sealed})</option>)}
        </select>
      </div>
      <div className="flex gap-1.5 mb-4 flex-wrap">
        <button onClick={() => { setKind(''); setPage(1) }} className={`px-3 py-1 rounded-full text-xs ${kind === '' ? 'bg-indigo-600 text-white' : 'bg-gray-100 dark:bg-gray-800'}`}>Todos</button>
        {types.map(t => (
          <button key={t.product_type} onClick={() => { setKind(t.product_type); setPage(1) }}
            className={`px-3 py-1 rounded-full text-xs ${kind === t.product_type ? 'bg-indigo-600 text-white' : 'bg-gray-100 dark:bg-gray-800'}`}>
            {SEALED_TYPES[t.product_type] ?? t.product_type} ({t.count})
          </button>
        ))}
      </div>
      {items === null && <p className="text-gray-400 text-sm">Cargando...</p>}
      {items && items.length === 0 && <p className="text-gray-400 text-center py-12">Sin productos sellados para este filtro.</p>}
      <div className="grid grid-cols-2 sm:grid-cols-3 md:grid-cols-4 lg:grid-cols-6 gap-3">
        {items?.map(p => (
          <div key={p.id} className="border dark:border-gray-700 rounded overflow-hidden bg-white dark:bg-gray-800 flex flex-col">
            <div className="aspect-square bg-gray-50 dark:bg-gray-900 flex items-center justify-center">
              {p.image_url ? <img src={p.image_url} alt={p.name} loading="lazy" className="max-h-full max-w-full object-contain"
                  onError={e => { (e.currentTarget as HTMLImageElement).style.display = 'none' }} />
                : <span className="text-xs text-gray-400 p-2 text-center">📦 {p.name}</span>}
            </div>
            <div className="p-2 flex-1 flex flex-col">
              <div className="text-xs font-medium line-clamp-2">{p.name}</div>
              <div className="text-[10px] text-gray-400 mt-0.5">{SEALED_TYPES[p.product_type] ?? p.product_type}{p.upc ? ` · UPC ${p.upc}` : ''}</div>
              <div className="mt-auto pt-1 flex justify-between items-baseline">
                <Price cents={p.price?.mxn_cents} className="text-lg font-bold tabular-nums" />
                <span className="text-[10px]"><PriceChange pct={p.price?.change_pct} /></span>
              </div>
              <InStoreLine stock={p.in_store} />
            </div>
          </div>
        ))}
      </div>
      {items && items.length === PER_PAGE && (
        <div className="flex justify-center mt-4 gap-2">
          <button disabled={page <= 1} onClick={() => setPage(p => p - 1)} className="px-3 py-1 border dark:border-gray-700 rounded text-sm disabled:opacity-30">‹</button>
          <span className="text-sm text-gray-500 py-1">{page}</span>
          <button onClick={() => setPage(p => p + 1)} className="px-3 py-1 border dark:border-gray-700 rounded text-sm">›</button>
        </div>
      )}
    </>
  )
}

export default function Catalog() {
  const enabledGames = useGames()
  const GAMES = [...enabledGames, { id: '', label: 'All', name: 'All' }]
  const { t } = useTranslation()
  const [tab, setTab] = useState<'cards' | 'sealed'>('cards')
  const [query, setQuery] = useState('')
  const [game, setGame] = useState('riftbound')
  useEffect(() => {
    if (enabledGames.length && game && !enabledGames.some(g => g.id === game)) setGame(enabledGames[0].id)
  }, [enabledGames, game])
  const [sets, setSets] = useState<SetItem[]>([])
  const [setId, setSetId] = useState('')
  const [sort, setSort] = useState<'number' | 'price' | 'name' | 'popular'>('price')
  const [popNote, setPopNote] = useState<{ text: string; computed_on: string | null; cards_with_score: number } | null>(null)
  useEffect(() => {
    if (sort !== 'popular') return
    api.get('/cards/popular-note', { params: { game } }).then(r => setPopNote(r.data)).catch(() => setPopNote(null))
  }, [sort, game])
  const [view, setView] = useState<'grid' | 'list'>(() => (localStorage.getItem('catalog_view') as any) || 'grid')
  useEffect(() => localStorage.setItem('catalog_view', view), [view])
  const [cards, setCards] = useState<CardItem[]>([])
  const [page, setPage] = useState(1)
  const [loading, setLoading] = useState(false)
  const [selected, setSelected] = useState<CardItem | null>(null)
  const [recentSearches, setRecentSearches] = useState<string[]>(() => {
    try { return JSON.parse(localStorage.getItem('recent_searches') || '[]') } catch { return [] }
  })

  useEffect(() => {
    setSetId('')
    if (!game) { setSets([]); return }
    api.get('/sets', { params: { game } }).then(r => setSets(r.data)).catch(() => setSets([]))
  }, [game])

  const saveSearch = (q: string) => {
    if (q.length < 2) return
    const updated = [q, ...recentSearches.filter(s => s !== q)].slice(0, 8)
    setRecentSearches(updated)
    localStorage.setItem('recent_searches', JSON.stringify(updated))
  }

  const load = useCallback(async () => {
    setLoading(true)
    try {
      if (query.length >= 2) {
        saveSearch(query)
        const { data } = await api.get('/cards/search', { params: { q: query, per_page: PER_PAGE, page, ...(game && { game }) } })
        setCards(data)
      } else if (game) {
        const { data } = await api.get('/cards/browse', { params: { game, sort, page, per_page: PER_PAGE, ...(setId && { set_id: setId }) } })
        setCards(data)
      } else {
        setCards([])
      }
    } catch { setCards([]) }
    setLoading(false)
  }, [query, game, page, setId, sort])

  useEffect(() => {
    if (tab !== 'cards') return
    const timer = setTimeout(load, 300)
    return () => clearTimeout(timer)
  }, [load, tab])

  return (
    <div className="p-6">
      <div className="flex items-center gap-4 mb-4 flex-wrap">
        <h1 className="text-2xl font-bold">{t('catalog.title')}</h1>
        <div className="flex rounded overflow-hidden border dark:border-gray-700 text-sm">
          <button onClick={() => setTab('cards')} className={`px-3 py-1 ${tab === 'cards' ? 'bg-indigo-600 text-white' : ''}`}>Cartas</button>
          <button onClick={() => setTab('sealed')} disabled={!game} className={`px-3 py-1 disabled:opacity-40 ${tab === 'sealed' ? 'bg-indigo-600 text-white' : ''}`}>Sellado</button>
        </div>
      </div>

      <div className="flex gap-1.5 mb-3 flex-wrap">
        {GAMES.map(g => (
          <button key={g.id} onClick={() => { setGame(g.id); setPage(1); if (!g.id) setTab('cards') }}
            className={`px-3 py-1 rounded-full text-xs font-medium transition ${game === g.id ? 'bg-indigo-600 text-white' : 'bg-gray-100 dark:bg-gray-800 text-gray-600 dark:text-gray-300 hover:bg-indigo-100 dark:hover:bg-indigo-900'}`}>
            {g.label}
          </button>
        ))}
      </div>

      {tab === 'sealed' && game && <SealedGrid game={game} sets={sets} />}

      {tab === 'cards' && (
        <>
          <div className="flex gap-2 mb-4 flex-wrap items-center">
            <input autoFocus placeholder={t('catalog.search_placeholder')} value={query}
              onChange={e => { setQuery(e.target.value); setPage(1) }}
              className="border dark:border-gray-700 dark:bg-gray-800 rounded px-3 py-1.5 w-72" />
            {game && query.length < 2 && (
              <>
                <select value={setId} onChange={e => { setSetId(e.target.value); setPage(1) }}
                  className="border dark:border-gray-700 dark:bg-gray-800 rounded px-2 py-1.5 text-sm">
                  <option value="">Todos los sets</option>
                  {sets.filter(s => s.cards > 0).map(s => (
                    <option key={s.id} value={s.id}>{s.name}{s.abbreviation ? ` (${s.abbreviation})` : ''} · {s.cards}</option>
                  ))}
                </select>
                <select value={sort} onChange={e => { setSort(e.target.value as any); setPage(1) }}
                  className="border dark:border-gray-700 dark:bg-gray-800 rounded px-2 py-1.5 text-sm">
                  <option value="price">Precio ↓</option>
                  <option value="number">Número</option>
                  <option value="name">Nombre</option>
                  <option value="popular">Populares</option>
                </select>
                {sort === 'popular' && popNote && (
                  <p className="basis-full text-xs text-gray-500">
                    {popNote.text} {!popNote.computed_on ? 'Todavía no se ha calculado; sale al día siguiente.' : popNote.cards_with_score ? `Calculado el ${popNote.computed_on}; ${popNote.cards_with_score} cartas con puntaje.` : `Calculado el ${popNote.computed_on}, pero aún no hay datos: se llena con los días (ventas, vistas y 14 días de precios).`}
                  </p>
                )}
              </>
            )}
            <div className="ml-auto flex rounded overflow-hidden border dark:border-gray-700 text-sm">
              <button onClick={() => setView('grid')} className={`px-2.5 py-1 ${view === 'grid' ? 'bg-gray-200 dark:bg-gray-700' : ''}`} title="Cuadrícula">▦</button>
              <button onClick={() => setView('list')} className={`px-2.5 py-1 ${view === 'list' ? 'bg-gray-200 dark:bg-gray-700' : ''}`} title="Lista">☰</button>
            </div>
          </div>

          {loading && <p className="text-gray-400 text-sm mb-2">{t('catalog.searching')}</p>}

          {view === 'list' ? (
            <CardList cards={cards} onOpen={setSelected} />
          ) : (
            <div className="grid grid-cols-2 sm:grid-cols-3 md:grid-cols-4 lg:grid-cols-5 xl:grid-cols-6 gap-3">
              {cards.map(card => <CardTile key={card.id} card={card} onOpen={() => setSelected(card)} />)}
            </div>
          )}

          {cards.length === PER_PAGE && (
            <div className="flex justify-center mt-4 gap-2">
              <button disabled={page <= 1} onClick={() => setPage(p => p - 1)} className="px-3 py-1 border dark:border-gray-700 rounded text-sm disabled:opacity-30">{t('inventory.prev')}</button>
              <span className="text-sm text-gray-500 py-1">{t('catalog.page')} {page}</span>
              <button onClick={() => setPage(p => p + 1)} className="px-3 py-1 border dark:border-gray-700 rounded text-sm">{t('inventory.next')}</button>
            </div>
          )}

          {query.length >= 2 && !loading && cards.length === 0 && (
            <p className="text-gray-400 text-center py-12">{t('add_modal.no_results')}</p>
          )}

          {query.length < 2 && !game && recentSearches.length > 0 && (
            <div className="py-4">
              <p className="text-xs text-gray-400 mb-2">Recent searches</p>
              <div className="flex flex-wrap gap-2">
                {recentSearches.map(s => (
                  <button key={s} onClick={() => setQuery(s)} className="text-xs bg-gray-100 dark:bg-gray-800 px-3 py-1 rounded hover:bg-indigo-100 dark:hover:bg-indigo-900">{s}</button>
                ))}
              </div>
            </div>
          )}
        </>
      )}

      {selected && <CardDetail card={selected} onClose={() => setSelected(null)} />}
    </div>
  )
}
