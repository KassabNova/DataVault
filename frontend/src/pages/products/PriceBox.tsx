// Suggested price with every step shown, and the per-item choices that drive it:
// basis (TCGplayer market or cost), markup % (empty = the configured rule) and tax.
import { useEffect, useState } from 'react'
import { Link } from 'react-router-dom'
import { api } from '../../services/api'
import { formatMXN } from '../../services/money'

export interface PriceChoice { basis: 'market' | 'cost' | null; markup_bp: number | null; tax_category_id: string | null }
export interface Breakdown {
  available: boolean; reason?: string; basis: 'market' | 'cost'
  tax: { id: string; name: string; rate_bp: number }; rounding: string; floor_cents: number
  market: { usd_cents: number; basis: string; source: string; stale: boolean } | null; cost_cents: number | null
  usd_to_mxn?: string; base_mxn_cents?: number; markup_bp?: number; default_markup_bp?: number; markup_source?: 'item' | 'config'
  rule?: string; net_before_rounding_cents?: number; with_tax_cents?: number; shelf_price_cents?: number
}
interface TaxCat { id: string; name: string; rate_bp: number; active: boolean }

const ROUNDING: Record<string, string> = { none: 'sin redondeo', up_1: 'hacia arriba a $1', up_5: 'hacia arriba a $5', up_10: 'hacia arriba a $10', nearest_5: 'al $5 más cercano', nearest_10: 'al $10 más cercano' }
const BASIS: Record<string, string> = { market: 'mercado', low: 'más bajo', mid: 'medio', scryfall: 'Scryfall' }
const pct = (bp: number) => `${bp >= 0 ? '+' : ''}${(bp / 100).toLocaleString('es-MX', { maximumFractionDigits: 2 })} %`
const usd = (c: number) => `US$${(c / 100).toLocaleString('en-US', { minimumFractionDigits: 2, maximumFractionDigits: 2 })}`
const input = 'bg-gray-50 dark:bg-gray-900 border dark:border-gray-700 rounded px-2 py-1 text-sm'

let taxCache: TaxCat[] | null = null

/** `source` is either an existing SKU id (GET /skus/:id/price-suggestion) or the create form's product (POST /skus/price-preview). */
export function PriceBox({ source, choice, onChoice, onUse, categoryTaxName }: {
  source: { skuId: number; costCents?: number | null } | { preview: Record<string, unknown> }
  choice: PriceChoice; onChoice: (c: PriceChoice) => void; onUse: (shelfCents: number) => void; categoryTaxName?: string
}) {
  const [b, setB] = useState<Breakdown | null>(null)
  const [taxes, setTaxes] = useState<TaxCat[]>(taxCache ?? [])
  const [markupText, setMarkupText] = useState(choice.markup_bp === null ? '' : String(choice.markup_bp / 100))
  useEffect(() => { if (!taxCache) api.get<TaxCat[]>('/tax-categories').then(r => { taxCache = r.data; setTaxes(r.data) }).catch(() => {}) }, [])

  const key = JSON.stringify([source, choice])
  useEffect(() => {
    const t = setTimeout(() => {
      const req = 'skuId' in source
        ? api.get<Breakdown>(`/skus/${source.skuId}/price-suggestion`, { params: {
            basis: choice.basis ?? undefined, tax_category_id: choice.tax_category_id ?? undefined,
            ...(choice.markup_bp === null ? { use_config: true } : { markup_bp: choice.markup_bp }),
            cost_cents: source.costCents ?? undefined } })
        : api.post<Breakdown>('/skus/price-preview', { ...source.preview, ...choice })
      req.then(r => setB(r.data)).catch(() => setB(null))
    }, 250)
    return () => clearTimeout(t)
  }, [key]) // eslint-disable-line react-hooks/exhaustive-deps

  const setMarkup = (text: string) => {
    setMarkupText(text)
    const n = Number(text.replace(',', '.'))
    if (text.trim() === '') onChoice({ ...choice, markup_bp: null })
    else if (Number.isFinite(n) && n >= -90 && n <= 1000) onChoice({ ...choice, markup_bp: Math.round(n * 100) })
  }
  const basis = choice.basis ?? b?.basis ?? 'market'
  const hasMarket = !!b?.market
  const btn = (on: boolean) => `px-3 py-1 text-xs border ${on ? 'bg-indigo-600 border-indigo-600 text-white' : 'dark:border-gray-700'} disabled:opacity-40`

  return (
    <div className="border dark:border-gray-700 rounded p-3 text-sm space-y-3">
      <div className="flex flex-wrap items-center gap-3">
        <span className="text-xs text-gray-500">Precio sugerido a partir de</span>
        <div className="flex">
          <button type="button" disabled={!hasMarket} onClick={() => onChoice({ ...choice, basis: 'market' })} className={btn(basis === 'market')} title={hasMarket ? '' : 'Sin precio de mercado para este producto'}>Mercado (TCGplayer)</button>
          <button type="button" onClick={() => onChoice({ ...choice, basis: 'cost' })} className={btn(basis === 'cost')}>Costo</button>
        </div>
        <label className="text-xs text-gray-500 flex items-center gap-1">Margen
          <input value={markupText} onChange={e => setMarkup(e.target.value)} inputMode="decimal" placeholder={b?.default_markup_bp !== undefined ? String(b.default_markup_bp / 100) : ''}
            className={`${input} w-16 text-right`} /> %
        </label>
        {choice.markup_bp !== null && <button type="button" onClick={() => setMarkup('')} className="text-xs text-indigo-500 hover:underline">usar configuración</button>}
        <label className="text-xs text-gray-500 flex items-center gap-1">Impuesto
          <select value={choice.tax_category_id ?? ''} onChange={e => onChoice({ ...choice, tax_category_id: e.target.value || null })} className={input}>
            <option value="">Según categoría{categoryTaxName ? ` (${categoryTaxName})` : ''}</option>
            {taxes.filter(t => t.active || t.id === choice.tax_category_id).map(t => <option key={t.id} value={t.id}>{t.name}</option>)}
          </select>
        </label>
      </div>

      {!b ? <p className="text-xs text-gray-500">Calculando…</p> : !b.available ? (
        <p className="text-xs text-amber-600">{b.reason === 'falta el costo' ? ('skuId' in source ? 'Este producto aún no tiene costo: recibe mercancía abajo con su costo (puedes marcar «incluye IVA»).' : 'Captura el costo para sugerir un precio sobre costo.') : b.reason}</p>
      ) : (
        <table className="w-full text-xs">
          <tbody className="[&_td]:py-0.5">
            {b.basis === 'market' && b.market ? (
              <tr><td className="text-gray-500">Precio {BASIS[b.market.basis] ?? b.market.basis} en {b.market.source === 'tcgcsv' ? 'TCGplayer' : b.market.source}{b.market.stale ? ' (desactualizado)' : ''}</td>
                <td className="text-right">{usd(b.market.usd_cents)} × {b.usd_to_mxn} <Link to="/tienda/configuracion" className="text-indigo-500" title="Tipo de cambio en Configuración → Precios">MXN/USD</Link></td>
                <td className="text-right w-28">{formatMXN(b.base_mxn_cents ?? 0)}</td></tr>
            ) : (
              <tr><td className="text-gray-500">Costo sin IVA</td><td /><td className="text-right w-28">{formatMXN(b.base_mxn_cents ?? 0)}</td></tr>
            )}
            <tr><td className="text-gray-500">Margen {b.markup_source === 'item' ? 'de este producto' : <>· {b.rule} <Link to="/tienda/configuracion" className="text-indigo-500">editar</Link></>}</td>
              <td className="text-right">{pct(b.markup_bp ?? 0)}</td><td className="text-right">{formatMXN(b.net_before_rounding_cents ?? 0)}</td></tr>
            <tr><td className="text-gray-500">{b.tax.name}</td><td className="text-right">{pct(b.tax.rate_bp)}</td><td className="text-right">{formatMXN(b.with_tax_cents ?? 0)}</td></tr>
            <tr><td className="text-gray-500">Redondeo {ROUNDING[b.rounding] ?? b.rounding}{(b.shelf_price_cents ?? 0) === b.floor_cents ? ' · precio mínimo' : ''}</td><td />
              <td className="text-right font-semibold text-base">{formatMXN(b.shelf_price_cents ?? 0)}</td></tr>
          </tbody>
        </table>
      )}
      {b?.available && b.shelf_price_cents !== undefined && (
        <button type="button" onClick={() => onUse(b.shelf_price_cents!)} className="text-xs bg-indigo-600 hover:bg-indigo-700 text-white rounded px-3 py-1">Usar {formatMXN(b.shelf_price_cents)} como precio</button>
      )}
      <p className="text-[11px] text-gray-500">Comprado a precio de lista: elige <b>Costo</b> con margen 0 % para venderlo al mismo precio (MSRP). El margen y el impuesto se guardan con el producto.</p>
    </div>
  )
}
