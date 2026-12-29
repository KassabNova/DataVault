// Receipt (E1 R7): 80 mm thermal or letter, printed with the browser.
import { formatMXN } from '../../services/money'
import { methodLabel, type PaperSize } from './util'

export interface SaleLineOut {
  id: number; seq: number; sku_id: number | null; description: string; quantity: number; unit_shelf_cents: number
  line_discount_cents: number; ticket_discount_cents: number; total_cents: number; tax_rate_bp: number
  condition: string | null; finish: string | null; returned_quantity: number
}
export interface SaleOut {
  id: number; number: string; status: string; created_at: string | null; subtotal_cents: number; discount_cents: number
  net_cents: number; tax_cents: number; total_cents: number; change_cents: number; staff_name: string | null
  lines: SaleLineOut[]; payments: { method: string; amount_cents: number; tendered_cents: number | null; reference: string | null }[]
  tax_by_rate: { rate_bp: number; net_cents: number; tax_cents: number; total_cents: number }[]
  returns: { id: number; refund_cents: number; refund_method: string }[]
  points_earned_cents?: number; points_redeemed_cents?: number
  customer?: { id: number; name: string; code: string | null; credit_cents: number; points_cents: number } | null
}
export interface ReceiptData { store: { store_name: string; address: string; rfc: string; footer: string }; sale: SaleOut }

const WHEN = new Intl.DateTimeFormat('es-MX', { dateStyle: 'short', timeStyle: 'short' })

/** The receipt itself. Rendered on screen and, inside #s7-print, for printing. */
export function Receipt({ data, paper }: { data: ReceiptData; paper: PaperSize }) {
  const { store, sale } = data
  const narrow = paper === '80mm'
  return (
    <div className={`s7-receipt bg-white text-black font-mono ${narrow ? 'w-[72mm] text-[11px]' : 'w-full max-w-[180mm] text-sm'} mx-auto p-3`}>
      <div className="text-center">
        <p className="font-bold text-base">{store.store_name || 'Sector Seven'}</p>
        {store.address && <p>{store.address}</p>}
        {store.rfc && <p>RFC {store.rfc}</p>}
        <p className="mt-1">Ticket {sale.number}</p>
        <p>{sale.created_at ? WHEN.format(new Date(`${sale.created_at}Z`)) : ''}{sale.staff_name ? ` · ${sale.staff_name}` : ''}</p>
        {sale.status === 'voided' && <p className="font-bold">*** ANULADA ***</p>}
      </div>
      <hr className="my-2 border-dashed border-black" />
      {sale.lines.map(l => (
        <div key={l.seq} className="mb-1">
          <div className="flex justify-between gap-2">
            <span className="break-words">{l.quantity} × {l.description}</span>
            <span className="shrink-0">{formatMXN(l.total_cents)}</span>
          </div>
          {(l.quantity > 1 || l.line_discount_cents > 0) && (
            <div className="pl-3 text-[0.9em]">
              {l.quantity > 1 && <span>@ {formatMXN(l.unit_shelf_cents)} </span>}
              {l.line_discount_cents > 0 && <span>desc. −{formatMXN(l.line_discount_cents)}</span>}
            </div>
          )}
        </div>
      ))}
      <hr className="my-2 border-dashed border-black" />
      <Line k="Subtotal" v={formatMXN(sale.subtotal_cents)} />
      {sale.discount_cents - (sale.points_redeemed_cents ?? 0) > 0 && <Line k="Descuento" v={`−${formatMXN(sale.discount_cents - (sale.points_redeemed_cents ?? 0))}`} />}
      {(sale.points_redeemed_cents ?? 0) > 0 && <Line k={`Puntos canjeados (${(sale.points_redeemed_cents ?? 0) / 100})`} v={`−${formatMXN(sale.points_redeemed_cents)}`} />}
      {sale.tax_by_rate.map(t => (
        <Line key={t.rate_bp} k={`IVA ${t.rate_bp / 100}% (base ${formatMXN(t.net_cents)})`} v={formatMXN(t.tax_cents)} />
      ))}
      <Line k="TOTAL" v={formatMXN(sale.total_cents)} strong />
      <div className="mt-1">
        {sale.payments.map((p, i) => (
          <Line key={i} k={`${methodLabel(p.method)}${p.reference ? ` (${p.reference})` : ''}`}
                v={formatMXN(p.method === 'cash' && p.tendered_cents ? p.tendered_cents : p.amount_cents)} />
        ))}
        {sale.change_cents > 0 && <Line k="Cambio" v={formatMXN(sale.change_cents)} />}
      </div>
      {sale.customer && (
        <div className="mt-2 pt-2 border-t border-dashed border-black">
          <p>Cliente: {sale.customer.name}{sale.customer.code ? ` (${sale.customer.code})` : ''}</p>
          {(sale.points_earned_cents ?? 0) > 0 && <Line k="Puntos ganados" v={`+${Math.trunc((sale.points_earned_cents ?? 0) / 100)}`} />}
          <Line k="Tus puntos" v={String(Math.trunc(sale.customer.points_cents / 100))} />
          {sale.customer.credit_cents > 0 && <Line k="Tu crédito" v={formatMXN(sale.customer.credit_cents)} />}
        </div>
      )}
      <p className="text-center mt-2">Precios con IVA incluido</p>
      {store.footer && <p className="text-center mt-1 whitespace-pre-line">{store.footer}</p>}
      <p className="text-center mt-2">¡Gracias por jugar en Sector Seven!</p>
    </div>
  )
}

function Line({ k, v, strong }: { k: string; v: string; strong?: boolean }) {
  return <div className={`flex justify-between gap-2 ${strong ? 'font-bold text-[1.15em]' : ''}`}><span>{k}</span><span>{v}</span></div>
}
