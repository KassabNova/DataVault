// Sell a single that isn't in stock yet: pick condition, language, finish and
// price, create the SKU with the copies on hand, then add it to the ticket.
import { useState } from 'react'
import { api } from '../../services/api'
import { finishLabel, formatMXN, parseMXN, type EffectivePrice } from '../../services/money'
import type { SkuLike } from './cart'
import { Modal } from './ShiftBar'
import { errorText } from './util'

export interface CatalogCard {
  id: string; name: string; game_id: string; set_id: string; collector_number: string; image_url: string | null
  prices: EffectivePrice[]; sku_ids: number[]
}

const CONDITIONS = ['NM', 'LP', 'MP', 'HP', 'DMG']

export function CardPickDialog({ card, onAdd, onClose }: { card: CatalogCard; onAdd: (sku: SkuLike, qty: number) => void; onClose: () => void }) {
  const finishes = card.prices.length ? card.prices.map(p => p.finish) : ['normal']
  const [condition, setCondition] = useState('NM')
  const [language, setLanguage] = useState('en')
  const [finish, setFinish] = useState(finishes[0])
  const [qty, setQty] = useState(1)
  const market = card.prices.find(p => p.finish === finish)
  const [price, setPrice] = useState(market ? String(Math.ceil(market.mxn_cents / 500) * 5) : '')
  const [error, setError] = useState('')
  const [busy, setBusy] = useState(false)

  const submit = async () => {
    const cents = parseMXN(price)
    if (cents === null || cents <= 0) { setError('Pon un precio'); return }
    setBusy(true); setError('')
    try {
      const { data } = await api.post('/skus', { source: 'card', card_id: card.id, condition, language, finish,
        shelf_price_cents: cents, quantity: qty })
      onAdd(data, qty)
    } catch (e) {
      // Already a SKU with this condition/language/finish: receive the copies and use it.
      const detail = (e as { response?: { data?: { detail?: { sku_id?: number } } } }).response?.data?.detail
      if (detail?.sku_id) {
        try {
          await api.post(`/skus/${detail.sku_id}/receive`, { quantity: qty })
          const { data } = await api.get(`/skus/${detail.sku_id}`)
          onAdd(data, qty)
        } catch (e2) { setError(errorText(e2)) }
      } else setError(errorText(e))
    } finally { setBusy(false) }
  }

  const chip = (on: boolean) => `px-3 py-1.5 rounded border dark:border-gray-700 text-sm ${on ? 'bg-indigo-600 text-white border-indigo-600' : ''}`
  return (
    <Modal title="Vender carta" onClose={onClose}>
      <div className="flex gap-3 mb-4">
        {card.image_url && <img src={card.image_url} alt="" className="w-20 rounded" />}
        <div>
          <p className="font-semibold">{card.name}</p>
          <p className="text-xs text-gray-500">{card.set_id.split(':').pop()?.toUpperCase()} · #{card.collector_number.replace(/#\d+$/, '')}</p>
          {card.prices.map(p => <p key={p.finish} className="text-xs text-gray-500">Mercado {finishLabel(p) || 'normal'}: {formatMXN(p.mxn_cents)}</p>)}
        </div>
      </div>
      <p className="text-xs text-gray-500 mb-1">Condición</p>
      <div className="flex flex-wrap gap-1.5 mb-3">{CONDITIONS.map(c => <button key={c} onClick={() => setCondition(c)} className={chip(condition === c)}>{c}</button>)}</div>
      <div className="grid grid-cols-2 gap-3 mb-3">
        <div>
          <p className="text-xs text-gray-500 mb-1">Acabado</p>
          <div className="flex flex-wrap gap-1.5">{finishes.map(f => <button key={f} onClick={() => setFinish(f)} className={chip(finish === f)}>{f === 'foil' ? 'Foil' : f === 'etched' ? 'Etched' : f === 'reverse' ? 'Reverse Holo' : f === 'first' ? '1st Edition' : 'Normal'}</button>)}</div>
        </div>
        <div>
          <p className="text-xs text-gray-500 mb-1">Idioma</p>
          <div className="flex flex-wrap gap-1.5">{['en', 'es', 'jp'].map(l => <button key={l} onClick={() => setLanguage(l)} className={chip(language === l)}>{l.toUpperCase()}</button>)}</div>
        </div>
      </div>
      <div className="grid grid-cols-2 gap-3">
        <label className="text-xs text-gray-500">Precio (IVA incluido)
          <input inputMode="decimal" value={price} onChange={e => setPrice(e.target.value)} className="w-full mt-1 bg-gray-50 dark:bg-gray-900 border dark:border-gray-700 rounded px-3 py-2 text-sm" />
        </label>
        <label className="text-xs text-gray-500">Copias
          <input type="number" min={1} value={qty} onChange={e => setQty(Math.max(1, Number(e.target.value)))} className="w-full mt-1 bg-gray-50 dark:bg-gray-900 border dark:border-gray-700 rounded px-3 py-2 text-sm" />
        </label>
      </div>
      <p className="text-xs text-gray-500 mt-2">Se da de alta en el inventario y se agrega al ticket.</p>
      {error && <p className="text-sm text-red-500 mt-2">{error}</p>}
      <button disabled={busy} onClick={submit} className="w-full mt-4 bg-indigo-600 hover:bg-indigo-700 text-white font-semibold rounded py-3">Agregar al ticket</button>
    </Modal>
  )
}
