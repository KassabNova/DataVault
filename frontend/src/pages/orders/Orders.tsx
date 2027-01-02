// Online orders (E1 task 10, R12): staff list, status changes, pickup at the
// counter (charged as a POS sale) and cancel (releases the reservation).
import { useCallback, useEffect, useState } from 'react'
import { api } from '../../services/api'
import { formatMXN } from '../../services/money'
import { useSession } from '../../app/session'
import { useToast } from '../../components/Toast'
import { useConfirm } from '../../components/ConfirmDialog'
import { PaymentDialog } from '../pos/PaymentDialog'
import type { PaymentDraft } from '../pos/cart'
import type { ReceiptData } from '../pos/Receipt'
import { ReceiptModal } from '../pos/ReceiptModal'
import { Modal, type ShiftReport } from '../pos/ShiftBar'
import { errorText, utc } from '../pos/util'
import { MascotEmpty } from '../../components/Mascot'

interface Customer { id: number; name: string; email: string; phone: string | null }
interface Item { sku_id: number; code: string | null; item_name: string; quantity: number; unit_price_cents: number; picked: boolean; locations?: { code: string; label: string | null; qty: number }[] }
interface Order {
  id: number; status: string; total_cents: number; pickup_date: string; pickup_time: string | null; notes: string | null
  payment_status: string; payment_method?: string | null; sale_id: number | null; created_at: string | null; customer: Customer | null; item_count: number; items?: Item[]
}

const STATUS: Record<string, { label: string; tone: string }> = {
  pending: { label: 'Nuevo', tone: 'bg-amber-500/20 text-amber-300' },
  confirmed: { label: 'Confirmado', tone: 'bg-sky-500/20 text-sky-300' },
  ready: { label: 'Listo', tone: 'bg-green-500/20 text-green-300' },
  picked_up: { label: 'Entregado', tone: 'bg-gray-500/20 text-gray-300' },
  cancelled: { label: 'Cancelado', tone: 'bg-red-500/20 text-red-300' },
}
const TABS = [
  { id: 'open', label: 'Por entregar' }, { id: 'picked_up', label: 'Entregados' },
  { id: 'cancelled', label: 'Cancelados' }, { id: '', label: 'Todos' },
]
const field = 'bg-gray-50 dark:bg-gray-900 border dark:border-gray-700 rounded px-3 py-2 text-sm'
const btn = 'bg-indigo-600 hover:bg-indigo-700 text-white font-semibold rounded px-4 py-2 text-sm disabled:opacity-50'
const DAY = new Intl.DateTimeFormat('es-MX', { weekday: 'short', day: 'numeric', month: 'short' })
const WHEN = new Intl.DateTimeFormat('es-MX', { dateStyle: 'short', timeStyle: 'short' })

const pickupLabel = (o: { pickup_date: string; pickup_time: string | null }) =>
  `${DAY.format(new Date(`${o.pickup_date}T12:00:00`))}${o.pickup_time ? ` · ${o.pickup_time}` : ''}`

function StatusChip({ status }: { status: string }) {
  const s = STATUS[status] ?? { label: status, tone: 'bg-gray-500/20' }
  return <span className={`text-xs px-2 py-0.5 rounded ${s.tone}`}>{s.label}</span>
}

// E19: online payment state (Mercado Pago); pay-at-pickup orders show nothing.
const PAY: Record<string, { label: string; tone: string }> = {
  paid: { label: 'Pagado en línea', tone: 'bg-green-500/20 text-green-300' },
  awaiting: { label: 'Pago OXXO/SPEI pendiente', tone: 'bg-amber-500/20 text-amber-300' },
  failed: { label: 'Pago rechazado', tone: 'bg-red-500/20 text-red-300' },
  pending: { label: 'Sin pagar (en línea)', tone: 'bg-gray-500/20' },
  processing: { label: 'Pago en proceso', tone: 'bg-gray-500/20' },
  refunded: { label: 'Reembolsado', tone: 'bg-gray-500/20' },
  charged_back: { label: 'Contracargo', tone: 'bg-red-500/30 text-red-200' },
}
function PayChip({ o }: { o: { payment_method?: string | null; payment_status: string; status: string } }) {
  if (o.payment_method !== 'mercadopago' || o.status === 'picked_up') return null
  const s = PAY[o.payment_status] ?? { label: o.payment_status, tone: 'bg-gray-500/20' }
  return <span className={`ml-1 text-xs px-2 py-0.5 rounded ${s.tone}`}>{s.label}</span>
}

export default function Orders() {
  const [tab, setTab] = useState('open')
  const [q, setQ] = useState('')
  const [rows, setRows] = useState<Order[]>([])
  const [counts, setCounts] = useState<Record<string, number>>({})
  const [open, setOpen] = useState<number | null>(null)

  const load = useCallback(async () => {
    const { data } = await api.get('/orders', { params: { status: tab || undefined, q: q.trim() || undefined, per_page: 100 } })
    setRows(data.items); setCounts(data.counts)
  }, [tab, q])
  useEffect(() => { const t = setTimeout(load, 200); return () => clearTimeout(t) }, [load])

  const openCount = (counts.pending ?? 0) + (counts.confirmed ?? 0) + (counts.ready ?? 0)
  const today = new Date().toISOString().slice(0, 10)
  return (
    <div className="p-6">
      <div className="flex flex-wrap items-center gap-3 mb-4">
        <h1 className="text-2xl font-bold mr-auto">Pedidos en línea</h1>
        <input value={q} onChange={e => setQ(e.target.value)} placeholder="Número, nombre o correo" className={`${field} w-72 max-w-full`} />
      </div>
      <div className="flex gap-1 mb-4 border-b dark:border-gray-700 overflow-x-auto">
        {TABS.map(t => (
          <button key={t.id} onClick={() => setTab(t.id)}
                  className={`px-3 py-2 text-sm -mb-px border-b-2 ${tab === t.id ? 'border-indigo-500 text-white' : 'border-transparent text-gray-400'}`}>
            {t.label}{t.id === 'open' && openCount > 0 && <span className="ml-1 text-xs bg-indigo-600 text-white rounded px-1.5">{openCount}</span>}
          </button>
        ))}
      </div>
      <div className="bg-white dark:bg-gray-800 rounded overflow-x-auto">
        <table className="w-full text-sm">
          <thead><tr className="text-left text-xs text-gray-500 uppercase">
            <th className="p-3">Pedido</th><th className="p-3">Cliente</th><th className="p-3">Recoge</th>
            <th className="p-3 text-right">Artículos</th><th className="p-3 text-right">Total</th><th className="p-3">Estado</th>
          </tr></thead>
          <tbody>
            {rows.map(o => (
              <tr key={o.id} onClick={() => setOpen(o.id)} className="border-t dark:border-gray-700 hover:bg-gray-50 cursor-pointer">
                <td className="p-3 font-semibold">#{o.id}<div className="text-xs text-gray-500 font-normal">{o.created_at && WHEN.format(utc(o.created_at))}</div></td>
                <td className="p-3">{o.customer?.name ?? '—'}<div className="text-xs text-gray-500">{o.customer?.email}</div></td>
                <td className={`p-3 ${tab === 'open' && o.pickup_date < today ? 'text-red-400' : tab === 'open' && o.pickup_date === today ? 'text-green-400 font-semibold' : ''}`}>
                  {pickupLabel(o)}
                </td>
                <td className="p-3 text-right">{o.item_count}</td>
                <td className="p-3 text-right font-semibold">{formatMXN(o.total_cents)}</td>
                <td className="p-3"><StatusChip status={o.status} /><PayChip o={o} /></td>
              </tr>
            ))}
            {rows.length === 0 && <tr><td colSpan={6}>{tab === 'open' ? <MascotEmpty pose="thumbsup" title="Todo entregado" hint="No hay pedidos en línea pendientes." /> : <MascotEmpty title="Sin pedidos" />}</td></tr>}
          </tbody>
        </table>
      </div>
      {open !== null && <OrderDialog id={open} onClose={() => setOpen(null)} onChanged={load} />}
    </div>
  )
}

function OrderDialog({ id, onClose, onChanged }: { id: number; onClose: () => void; onChanged: () => void }) {
  const toast = useToast()
  const confirm = useConfirm()
  const [order, setOrder] = useState<Order | null>(null)
  const [shift, setShift] = useState<ShiftReport | null>(null)
  const [paying, setPaying] = useState(false)
  const [busy, setBusy] = useState(false)
  const [receipt, setReceipt] = useState<ReceiptData | null>(null)
  const [refunding, setRefunding] = useState(false)
  const { isOwner } = useSession()

  useEffect(() => {
    api.get<Order>(`/orders/${id}`).then(r => setOrder(r.data)).catch(e => toast(errorText(e), 'error'))
    api.get('/shifts/current').then(r => setShift(r.data.shift)).catch(() => setShift(null))
  }, [id, toast])

  const setStatus = async (status: string) => {
    if (status === 'cancelled' && !await confirm({ title: `Cancelar pedido #${id}`, danger: true, confirmText: 'Cancelar pedido',
      message: 'Los artículos vuelven a estar disponibles y le avisamos al cliente por correo.' })) return
    setBusy(true)
    try {
      const { data } = await api.patch<Order>(`/orders/${id}/status`, null, { params: { status } })
      setOrder(data); onChanged()
      toast(status === 'ready' ? 'Marcado como listo; le enviamos un correo al cliente' : status === 'cancelled' ? 'Pedido cancelado' : 'Pedido confirmado')
    } catch (e) { toast(errorText(e), 'error') } finally { setBusy(false) }
  }

  const cancelPaid = async (refund_to: 'mercadopago' | 'store_credit') => {
    if (!await confirm({ title: `Cancelar pedido #${id}`, danger: true, confirmText: 'Cancelar y reembolsar',
      message: refund_to === 'mercadopago' ? 'Le devolvemos el pago a su tarjeta por Mercado Pago, los artículos vuelven a la venta y le avisamos por correo.'
        : 'Le damos el total como crédito de tienda, los artículos vuelven a la venta y le avisamos por correo.' })) return
    setBusy(true)
    try {
      const { data } = await api.post<Order>(`/orders/${id}/cancel-paid`, { refund_to })
      setOrder(data); setRefunding(false); onChanged()
      toast(refund_to === 'mercadopago' ? 'Pedido cancelado; reembolso enviado a Mercado Pago' : 'Pedido cancelado; crédito de tienda agregado')
    } catch (e) { toast(errorText(e), 'error') } finally { setBusy(false) }
  }

  const pickup = async (payments: PaymentDraft[]) => {
    if (!order) return
    setBusy(true)
    try {
      const { data } = await api.post(`/orders/${id}/pickup`, { payments, expected_total_cents: order.total_cents })
      setPaying(false); onChanged()
      const r = await api.get<ReceiptData>(`/sales/${data.sale_id}/receipt`)
      setReceipt(r.data)
    } catch (e) { toast(errorText(e), 'error') } finally { setBusy(false) }
  }

  if (receipt) {
    return (
      <ReceiptModal data={receipt} title={`Pedido #${id} entregado`} onClose={onClose}>
        <div className="text-center mb-3">
          <p className="text-sm text-gray-500">Venta {receipt.sale.number} · {formatMXN(receipt.sale.total_cents)}</p>
          {receipt.sale.change_cents > 0 && <p className="text-3xl font-bold text-green-600">Cambio {formatMXN(receipt.sale.change_cents)}</p>}
        </div>
      </ReceiptModal>
    )
  }
  if (paying && order) return <PaymentDialog total={order.total_cents} shiftOpen={Boolean(shift)} busy={busy} onPay={pickup} onClose={() => setPaying(false)} />

  const live = order && ['pending', 'confirmed', 'ready'].includes(order.status)
  const paidOnline = order?.payment_method === 'mercadopago' && order.payment_status === 'paid'
  const blocked = order?.payment_method === 'mercadopago' && ['refunded', 'charged_back'].includes(order.payment_status)
  return (
    <Modal title={`Pedido #${id}`} onClose={onClose} wide>
      {!order ? <p className="text-gray-500 text-sm">Cargando…</p> : (
        <>
          <div className="flex flex-wrap items-start gap-4 mb-4 text-sm">
            <div className="mr-auto">
              <p className="font-semibold">{order.customer?.name}</p>
              <p className="text-gray-500">{order.customer?.email}{order.customer?.phone && ` · ${order.customer.phone}`}</p>
            </div>
            <div className="text-right">
              <StatusChip status={order.status} /><PayChip o={order} />
              <p className="text-gray-500 mt-1">Recoge {pickupLabel(order)}</p>
            </div>
          </div>
          {order.notes && <p className="text-sm bg-gray-50 dark:bg-gray-900 rounded p-3 mb-4">“{order.notes}”</p>}
          <table className="w-full text-sm mb-4">
            <thead><tr className="text-xs text-gray-500 text-left"><th className="py-1">Artículo</th><th className="text-right">Cant.</th><th className="text-right">Precio</th><th className="text-right">Importe</th></tr></thead>
            <tbody>
              {order.items?.map(it => (
                <tr key={it.sku_id} className="border-t dark:border-gray-700">
                  <td className="py-2">{it.item_name}<div className="text-xs text-gray-500">{it.code}{it.locations?.length ? <span className="ml-2 text-indigo-400">📍 {it.locations.map(l => `${l.code}${l.label ? ` (${l.label})` : ''} ×${l.qty}`).join(' · ')}</span> : null}</div></td>
                  <td className="text-right">{it.quantity}</td>
                  <td className="text-right">{formatMXN(it.unit_price_cents)}</td>
                  <td className="text-right">{formatMXN(it.unit_price_cents * it.quantity)}</td>
                </tr>
              ))}
              <tr className="border-t dark:border-gray-700 font-bold"><td className="py-2" colSpan={3}>Total (IVA incluido)</td><td className="text-right">{formatMXN(order.total_cents)}</td></tr>
            </tbody>
          </table>
          {order.status === 'picked_up' && order.sale_id && (
            <button onClick={async () => setReceipt((await api.get<ReceiptData>(`/sales/${order.sale_id}/receipt`)).data)}
                    className="text-sm text-indigo-400 hover:underline">Ver ticket de la venta</button>
          )}
          {live && (
            <>
              <p className="text-xs text-gray-500 mb-2">
                {order.status === 'pending' && 'Junta los artículos y márcalo como listo: el cliente recibe un correo. '}
                {paidOnline ? <span className="text-green-500 font-semibold">Ya está pagado con Mercado Pago: entrégalo sin cobrar.{!isOwner && ' Si el cliente quiere cancelar, lo aprueba el dueño.'}</span>
                  : blocked ? <span className="text-red-400 font-semibold">El pago en línea se reembolsó o tiene contracargo: no lo entregues; avísale al dueño.</span>
                  : <>Se cobra al entregar{!shift && '; para cobrar en efectivo abre la caja en Caja'}.</>}
              </p>
              <div className="flex flex-wrap gap-2">
                {order.status === 'pending' && <button disabled={busy} onClick={() => setStatus('confirmed')} className="border dark:border-gray-700 rounded px-4 py-2 text-sm">Confirmar</button>}
                {order.status !== 'ready' && <button disabled={busy} onClick={() => setStatus('ready')} className="border dark:border-gray-700 rounded px-4 py-2 text-sm">Marcar listo y avisar</button>}
                {paidOnline
                  ? <button disabled={busy} onClick={() => pickup([])} className={btn}>Entregar (ya pagado)</button>
                  : !blocked && <button disabled={busy} onClick={() => setPaying(true)} className={btn}>Entregar y cobrar {formatMXN(order.total_cents)}</button>}
                {!paidOnline && <button disabled={busy} onClick={() => setStatus('cancelled')} className="ml-auto text-sm text-red-400 hover:underline">Cancelar pedido</button>}
                {paidOnline && !refunding && isOwner && <button disabled={busy} onClick={() => setRefunding(true)} className="ml-auto text-sm text-red-400 hover:underline">Cancelar y reembolsar</button>}
              </div>
              {paidOnline && refunding && (
                <div className="mt-3 rounded border border-red-400/40 p-3 text-sm flex flex-wrap items-center gap-2">
                  <span className="mr-auto">¿Cómo le regresamos {formatMXN(order.total_cents)}? Pregúntale al cliente.</span>
                  <button disabled={busy} onClick={() => cancelPaid('mercadopago')} className="border dark:border-gray-700 rounded px-3 py-1.5">A su tarjeta (Mercado Pago)</button>
                  <button disabled={busy} onClick={() => cancelPaid('store_credit')} className="border dark:border-gray-700 rounded px-3 py-1.5">Crédito de tienda</button>
                  <button onClick={() => setRefunding(false)} className="text-gray-500">No cancelar</button>
                </div>
              )}
            </>
          )}
        </>
      )}
    </Modal>
  )
}
