// Trade-in receipt for the seller (E6 R2.7): 80 mm thermal or letter.
import { formatMXN } from '../../services/money'
import { methodLabel, utc, type PaperSize } from '../pos/util'

export interface TradeLine {
  seq: number; card_id: string; name: string; set_id: string | null; collector_number: string | null; rarity: string | null
  image_url: string | null; quantity: number; condition: string; language: string; finish: string; market_cents: number | null
  suggested_cents: number; offer_cents: number; edited: boolean; flagged: boolean; excluded_reason: string | null; sku_id: number | null
}
export interface Trade {
  id: number; status: string; seller_name: string | null; customer_id: number | null
  customer: { id: number; name: string; code: string | null; credit_cents: number; points_cents: number; points: number; email: string; phone: string | null } | null; notes: string | null; payout_method: string; payout_reference: string | null
  cash_offer_cents: number; credit_offer_cents: number; total_payout_cents: number; staff_name: string | null
  created_at: string | null; accepted_at: string | null; flagged_count: number; units: number; lines: TradeLine[]
  quote_id?: number | null
}
export interface TradeReceiptData { store: { store_name: string; address: string; rfc: string }; trade: Trade }

const WHEN = new Intl.DateTimeFormat('es-MX', { dateStyle: 'short', timeStyle: 'short' })

export function TradeReceipt({ data, paper }: { data: TradeReceiptData; paper: PaperSize }) {
  const { store, trade } = data
  const narrow = paper === '80mm'
  const adjusted = trade.total_payout_cents !== trade.cash_offer_cents
  return (
    <div className={`s7-receipt bg-white text-black font-mono ${narrow ? 'w-[72mm] text-[11px]' : 'w-full max-w-[180mm] text-sm'} mx-auto p-3`}>
      <div className="text-center">
        <p className="font-bold text-base">{store.store_name || 'Sector Seven'}</p>
        {store.address && <p>{store.address}</p>}
        <p className="mt-1 font-bold">COMPROBANTE DE COMPRA #{trade.id}</p>
        <p>{trade.accepted_at ? WHEN.format(utc(trade.accepted_at)) : ''}{trade.staff_name ? ` · ${trade.staff_name}` : ''}</p>
        {trade.seller_name && <p>Vendedor: {trade.seller_name}</p>}
      </div>
      <hr className="my-2 border-dashed border-black" />
      {trade.lines.map(l => (
        <div key={l.seq} className="mb-1">
          <div className="flex justify-between gap-2">
            <span className="break-words">{l.quantity} × {l.name}</span>
            <span className="shrink-0">{formatMXN(l.offer_cents * l.quantity)}</span>
          </div>
          <div className="pl-3 text-[0.9em]">{l.set_id?.split(':')[1]?.toUpperCase()} {l.collector_number} · {l.condition}{l.finish !== 'normal' && ` · ${l.finish}`} · {l.language.toUpperCase()}{l.quantity > 1 && ` · @ ${formatMXN(l.offer_cents)}`}</div>
        </div>
      ))}
      <hr className="my-2 border-dashed border-black" />
      {trade.payout_method === 'credit'
        ? <Row k="Oferta en efectivo" v={formatMXN(trade.cash_offer_cents)} />
        : adjusted && <Row k="Suma de ofertas" v={formatMXN(trade.cash_offer_cents)} />}
      <Row k={trade.payout_method === 'credit' ? 'TOTAL EN CRÉDITO' : 'TOTAL PAGADO'} v={formatMXN(trade.total_payout_cents)} strong />
      {trade.payout_method === 'credit' && trade.customer && <p className="mt-1">Crédito de tienda a {trade.customer.name}{trade.customer.code ? ` (${trade.customer.code})` : ''}. Saldo: {formatMXN(trade.customer.credit_cents)}</p>}
      <Row k={`${trade.payout_method === 'credit' ? 'Crédito de tienda' : methodLabel(trade.payout_method)}${trade.payout_reference ? ` (${trade.payout_reference})` : ''}`} v={formatMXN(trade.total_payout_cents)} />
      <p className="mt-3">El vendedor declara que las cartas son de su propiedad y auténticas.</p>
      <p className="mt-6 border-t border-black text-center pt-1">Firma del vendedor</p>
    </div>
  )
}

function Row({ k, v, strong }: { k: string; v: string; strong?: boolean }) {
  return <div className={`flex justify-between gap-2 ${strong ? 'font-bold text-[1.15em]' : ''}`}><span>{k}</span><span>{v}</span></div>
}
