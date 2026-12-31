import { useEffect, useState } from 'react'
import { Link, useSearchParams } from 'react-router-dom'
import { api } from '../../services/api'
import { gameStyle, money, toCartItem, useShopData, type ShopItem } from '../../components/shop/data'
import { StockNote } from '../../components/shop/ui'
import { useToast } from '../../components/Toast'
import { useCart } from './ShopCart'

interface Offer extends ShopItem { languages: string[] }
interface CardDetail {
  card: { id: string; name: string; game_id: string; rarity: string | null; card_type: string | null; collector_number: string
          set: { id: string; name: string; code: string | null }; image_url: string | null }
  finishes: string[]
  market: Record<string, { mxn: number; basis: string; source: string; stale: boolean }>
  conditions: { condition: string; label: string; offers: Record<string, Offer> }[]
  in_stock: number
}

const FINISH: Record<string, string> = { normal: 'Normal', foil: 'Foil', etched: 'Etched', reverse: 'Reverse Holo', first: '1st Edition' }
const CONDITION_HELP: Record<string, string> = {
  NM: 'Como recién salida del sobre.',
  LP: 'Desgaste mínimo en orillas o esquinas.',
  MP: 'Desgaste visible, sin dobleces.',
  HP: 'Muy jugada; puede tener marcas.',
  DMG: 'Dañada (doblez, rasgadura o agua).',
}

/** /carta?id=<card id>: one card, every copy we sell, by condition and finish. */
export default function ShopCard() {
  const [params] = useSearchParams()
  const id = params.get('id') ?? ''
  const [state, setState] = useState<{ id: string; data: CardDetail | null; error: boolean }>({ id: '', data: null, error: false })
  const { data: { store } } = useShopData()
  const { addItem } = useCart()
  const toast = useToast()

  useEffect(() => {
    let cancelled = false
    api.get<CardDetail>('/public/shop/card', { params: { id } })
      .then(r => { if (!cancelled) setState({ id, data: r.data, error: false }) })
      .catch(() => { if (!cancelled) setState({ id, data: null, error: true }) })
    return () => { cancelled = true }
  }, [id])

  if (state.id !== id) return <p className="text-gray-400 py-16 text-center">Cargando…</p>
  if (state.error || !state.data) {
    return (
      <div className="text-center py-16">
        <img src="/brand/mascot-throw.webp" alt="" className="w-40 mx-auto mb-4 opacity-80" />
        <p className="text-white font-semibold">No encontramos esa carta.</p>
        <Link to="/catalogo" className="text-s7-neon hover:text-white text-sm">Volver al catálogo →</Link>
      </div>
    )
  }

  const { card, finishes, market, conditions, in_stock } = state.data
  const g = gameStyle(card.game_id)
  const add = (o: Offer) => { addItem(toCartItem(o)); toast(`${card.name} (${o.condition}${o.is_foil ? ' foil' : ''}) → carrito`) }
  const ask = store.whatsapp
    ? `https://wa.me/${store.whatsapp}?text=${encodeURIComponent(`Hola Sector Seven, ¿tienen ${card.name} (${card.set.name})?`)}`
    : null

  return (
    <div>
      <nav className="font-s7-mono text-xs uppercase tracking-widest text-gray-500 mb-6 flex gap-2 flex-wrap">
        <Link to="/" className="hover:text-white">Inicio</Link><span>/</span>
        <Link to={`/catalogo?game=${card.game_id}`} className="hover:text-white" style={{ color: g.accent }}>{g.short}</Link><span>/</span>
        <Link to={`/catalogo?game=${card.game_id}&type=single`} className="hover:text-white">Singles</Link>
      </nav>

      <div className="grid md:grid-cols-[minmax(0,380px)_1fr] gap-8 lg:gap-12">
        <div className="relative">
          <div className="absolute -inset-6 rounded-full blur-3xl opacity-40" style={{ background: g.accent }} aria-hidden />
          {card.image_url
            ? <img src={card.image_url} alt={card.name} className="relative w-full rounded-[4%] shadow-2xl" />
            : <div className="relative aspect-[5/7] s7-cut bg-s7-panel border border-s7-line flex items-center justify-center font-s7-mono text-4xl" style={{ color: g.accent }}>{g.short}</div>}
        </div>

        <div className="min-w-0">
          <p className="font-s7-mono text-xs tracking-[0.3em] uppercase mb-2" style={{ color: g.accent }}>// {g.blurb || card.game_id}</p>
          <h1 className="text-3xl sm:text-4xl font-bold text-white leading-tight">{card.name}</h1>
          <p className="mt-2 text-gray-400">
            {[card.set.name, `#${card.collector_number.replace(/#\d+$/, '')}`, card.rarity, card.card_type].filter(Boolean).join(' · ')}
          </p>

          {/* Market reference */}
          {Object.keys(market).length > 0 && (
            <div className="mt-6 flex flex-wrap gap-3">
              {finishes.filter(f => market[f]).map(f => (
                <div key={f} className="s7-cut-sm bg-s7-night border border-s7-line px-4 py-2">
                  <p className="font-s7-mono text-[10px] uppercase tracking-widest text-gray-500">Mercado · {FINISH[f] ?? f}</p>
                  <p className="text-white font-semibold">{money(Math.round(market[f].mxn))}</p>
                </div>
              ))}
              <p className="basis-full text-xs text-gray-500">Referencia de TCGplayer convertida a pesos; nuestro precio está en la tabla.</p>
            </div>
          )}

          {/* Prices per condition */}
          <h2 className="mt-8 mb-3 font-s7-mono text-xs uppercase tracking-[0.3em] text-s7-cyan">
            // precio por condición {in_stock > 0 ? `· ${in_stock} disponibles` : ''}
          </h2>
          <div className="s7-cut-sm border border-s7-line overflow-x-auto">
            <table className="w-full text-sm">
              <thead className="bg-s7-night">
                <tr>
                  <th className="text-left font-s7-mono text-[10px] uppercase tracking-widest text-gray-500 px-4 py-3">Condición</th>
                  {finishes.map(f => (
                    <th key={f} className="text-left font-s7-mono text-[10px] uppercase tracking-widest text-gray-500 px-4 py-3">{FINISH[f] ?? f}</th>
                  ))}
                </tr>
              </thead>
              <tbody className="divide-y divide-s7-line">
                {conditions.map(c => (
                  <tr key={c.condition} className={Object.keys(c.offers).length ? 'bg-s7-panel/60' : ''}>
                    <td className="px-4 py-3 align-top">
                      <span className="font-s7-mono text-white font-bold">{c.condition}</span>
                      <span className="block text-xs text-gray-400">{c.label}</span>
                      <span className="block text-[11px] text-gray-500">{CONDITION_HELP[c.condition]}</span>
                    </td>
                    {finishes.map(f => {
                      const o = c.offers[f]
                      return (
                        <td key={f} className="px-4 py-3 align-top">
                          {o ? (
                            <div className="flex flex-wrap items-center gap-3">
                              <div>
                                <p className="text-lg font-bold text-white">{money(o.price)}</p>
                                <p className="font-s7-mono text-[10px] uppercase text-gray-400">{o.languages.join(' · ')}</p>
                                <StockNote available={o.available} />
                              </div>
                              <button onClick={() => add(o)} className="s7-cut-sm bg-s7-violet hover:bg-s7-neon hover:text-s7-ink text-white text-xs font-semibold px-3 py-2">
                                Agregar
                              </button>
                            </div>
                          ) : <span className="text-gray-600">—</span>}
                        </td>
                      )
                    })}
                  </tr>
                ))}
              </tbody>
            </table>
          </div>

          <div className="mt-6 flex flex-wrap items-center gap-3 text-sm text-gray-400">
            <span>{in_stock ? '¿Buscas otra condición o idioma?' : 'No la tenemos en línea ahora.'} Pregúntanos, puede estar en tienda.</span>
            {ask && <a href={ask} target="_blank" rel="noreferrer" className="s7-cut-sm border border-s7-cyan text-s7-cyan hover:bg-s7-cyan hover:text-s7-ink px-3 py-1.5 font-semibold">WhatsApp</a>}
          </div>
        </div>
      </div>
    </div>
  )
}
