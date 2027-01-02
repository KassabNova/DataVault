import { useCallback, useEffect, useRef, useState } from 'react'
import { Link, useParams, useSearchParams } from 'react-router-dom'
import { api } from '../../services/api'
import { money, useShopData } from '../../components/shop/data'
import { useSession } from '../../app/session'
import { Mascot } from '../../components/Mascot'

interface OrderLine { sku_id: number; item_name: string; quantity: number; unit_price: number }
interface Payment {
  id: number; status: string; status_detail: string | null; method: string; checkout_url: string | null
  ticket_url: string | null; reference: string | null; error: boolean; expires_at: string | null; decline: string | null
}
interface Order {
  id: number; status: string; total: number; pickup_date: string; pickup_time: string | null
  notes: string | null; created_at: string | null; items?: OrderLine[]
  payment_status?: string; payment_method?: string | null; payment?: Payment | null
}

// Why a card was declined, from Mercado Pago's status_detail (the rest get the generic text).
const DECLINE: Record<string, string> = {
  cc_rejected_insufficient_amount: 'la tarjeta no tiene fondos suficientes',
  cc_rejected_bad_filled_security_code: 'el código de seguridad no es correcto',
  cc_rejected_bad_filled_date: 'la fecha de vencimiento no es correcta',
  cc_rejected_bad_filled_card_number: 'el número de tarjeta no es correcto',
  cc_rejected_call_for_authorize: 'tu banco pide que autorices el pago; llámales e inténtalo de nuevo',
  cc_rejected_card_disabled: 'la tarjeta está desactivada',
  cc_rejected_duplicated_payment: 'ya hiciste un pago igual hace poco',
  cc_rejected_high_risk: 'Mercado Pago no aprobó el pago; prueba con otro medio',
  cc_rejected_max_attempts: 'se alcanzó el límite de intentos con esa tarjeta',
  cc_rejected_invalid_installments: 'esa tarjeta no acepta esos meses',
}
// Orders API names are shorter (rejected_by_issuer, insufficient_amount…); match by keyword when not listed.
function declineText(detail: string | null | undefined) {
  if (!detail) return 'el pago fue rechazado o cancelado'
  if (DECLINE[detail]) return DECLINE[detail]
  if (detail.includes('insufficient')) return DECLINE.cc_rejected_insufficient_amount
  if (detail.includes('security_code')) return DECLINE.cc_rejected_bad_filled_security_code
  if (detail.includes('call_for_auth')) return DECLINE.cc_rejected_call_for_authorize
  if (detail.includes('high_risk') || detail.includes('fraud')) return DECLINE.cc_rejected_high_risk
  if (detail.includes('issuer')) return 'tu banco rechazó el pago; prueba con otra tarjeta u otro medio'
  if (detail.includes('expired')) return 'venció el tiempo para pagar'
  return 'el pago fue rechazado o cancelado'
}
const WHEN = new Intl.DateTimeFormat('es-MX', { weekday: 'long', day: 'numeric', month: 'long', hour: '2-digit', minute: '2-digit' })
const OPEN_PAY = ['pending', 'processing', 'awaiting']
// Worth asking Mercado Pago again: the order isn't paid and its latest attempt is still open on MP's side.
const stillOpen = (o: Order) => o.payment_method === 'mercadopago' && o.payment_status !== 'paid' && !o.payment?.error
  && ['created', 'processing', 'action_required'].includes(o.payment?.status ?? '')

function PaymentBox({ order, onChange, returned }: { order: Order; onChange: (o: Order) => void; returned: boolean }) {
  const [busy, setBusy] = useState(false)
  const [online, setOnline] = useState(false)
  const p = order.payment
  const ps = order.payment_status ?? 'pending'
  const open = order.status !== 'cancelled' && order.status !== 'picked_up'
  useEffect(() => { api.get('/public/payments/options').then(r => setOnline(Boolean(r.data.mercadopago))).catch(() => {}) }, [])

  const pay = async () => {
    setBusy(true)
    try {
      const { data } = await api.post<Order>(`/public/orders/${order.id}/pay`)
      if (data.payment?.checkout_url) window.location.assign(data.payment.checkout_url)
      else onChange(data)
    } catch { setBusy(false) }
  }
  const box = 'mt-6 s7-cut-sm border p-5'
  if (ps === 'paid') return (
    <section className={`${box} border-[#5dff9b]/60 bg-[#5dff9b]/10`}>
      <p className="text-white font-semibold">✓ Pagado con Mercado Pago</p>
      <p className="text-sm text-gray-300">Sólo menciona tu número de pedido al recoger.</p>
    </section>)
  if (!open) return null
  if (order.payment_method !== 'mercadopago') return online ? (
    <section className={`${box} border-s7-line bg-s7-panel flex flex-wrap gap-3 items-center justify-between`}>
      <p className="text-sm text-gray-300">Pagas al recoger. ¿Prefieres pagar ya?</p>
      <button onClick={pay} disabled={busy} className="s7-cut-sm border border-s7-violet text-white hover:bg-s7-violet px-4 py-2 text-sm font-semibold disabled:opacity-50">
        {busy ? 'Abriendo…' : 'Pagar con Mercado Pago'}</button>
    </section>) : null
  if (ps === 'awaiting') return (
    <section className={`${box} border-s7-neon/60 bg-s7-neon/10`}>
      <p className="text-white font-semibold">Pago pendiente</p>
      <p className="text-sm text-gray-300">Completa tu pago en OXXO o por transferencia{p?.expires_at ? <> antes del <b>{WHEN.format(new Date(p.expires_at))}</b></> : ''}.
        Te apartamos los artículos mientras tanto; se acredita en un par de horas.</p>
      {p?.reference && <p className="mt-2 font-s7-mono text-sm text-white break-all">Referencia: {p.reference}</p>}
      {p?.ticket_url && <a href={p.ticket_url} target="_blank" rel="noreferrer" className="inline-block mt-3 s7-cut-sm bg-s7-violet hover:bg-s7-neon hover:text-s7-ink text-white px-4 py-2 text-sm font-semibold">Ver ficha de pago</a>}
    </section>)
  if (ps === 'failed' || p?.error) return (
    <section className={`${box} border-s7-pink/60 bg-s7-pink/10`}>
      <p className="text-white font-semibold">{p?.error ? 'No pudimos abrir Mercado Pago' : 'Tu pago no se completó'}</p>
      <p className="text-sm text-gray-300">{p?.error ? 'Intenta de nuevo en un momento.' : `No se cobró nada: ${declineText(p?.decline ?? p?.status_detail)}.`} Tus artículos siguen apartados.</p>
      <button onClick={pay} disabled={busy} className="mt-3 s7-cut-sm bg-s7-violet hover:bg-s7-neon hover:text-s7-ink text-white px-4 py-2 text-sm font-semibold disabled:opacity-50">
        {busy ? 'Abriendo…' : 'Intentar de nuevo'}</button>
    </section>)
  return (
    <section className={`${box} border-s7-line bg-s7-panel`}>
      {returned ? <>
        <p className="text-white font-semibold">Confirmando tu pago…</p>
        <p className="text-sm text-gray-300">Mercado Pago nos avisa en unos segundos. No cierres esta página si acabas de pagar.</p>
      </> : <>
        <p className="text-white font-semibold">Aún no recibimos tu pago</p>
        <p className="text-sm text-gray-300">Tus artículos están apartados{p?.expires_at ? ` hasta el ${WHEN.format(new Date(p.expires_at))}` : ''}.</p>
      </>}
      {p?.checkout_url && <a href={p.checkout_url} className="inline-block mt-3 s7-cut-sm bg-s7-violet hover:bg-s7-neon hover:text-s7-ink text-white px-4 py-2 text-sm font-semibold">Ir a pagar</a>}
    </section>)
}

const FLOW = ['pending', 'confirmed', 'ready', 'picked_up'] as const
const STATUS: Record<string, { label: string; tone: string; help: string }> = {
  pending: { label: 'Recibido', tone: 'bg-s7-neon text-s7-ink', help: 'Lo estamos revisando.' },
  confirmed: { label: 'Confirmado', tone: 'bg-s7-cyan text-s7-ink', help: 'Estamos juntando tus artículos.' },
  ready: { label: 'Listo para recoger', tone: 'bg-[#5dff9b] text-s7-ink', help: 'Pasa a la tienda cuando quieras.' },
  picked_up: { label: 'Entregado', tone: 'bg-s7-line text-gray-300', help: '¡Gracias por tu compra!' },
  cancelled: { label: 'Cancelado', tone: 'bg-s7-pink text-s7-ink', help: 'Este pedido se canceló.' },
}
const DATE = new Intl.DateTimeFormat('es-MX', { weekday: 'long', day: 'numeric', month: 'long' })
const pickupLabel = (o: Order) => {
  const day = DATE.format(new Date(`${o.pickup_date}T12:00:00`))
  return `${day[0].toUpperCase()}${day.slice(1)}${o.pickup_time ? ` · ${o.pickup_time}` : ''}`
}

function Badge({ status }: { status: string }) {
  const s = STATUS[status] ?? { label: status, tone: 'bg-s7-line text-gray-300' }
  return <span className={`font-s7-mono text-[10px] uppercase tracking-widest px-2 py-1 ${s.tone}`}>{s.label}</span>
}

export function OrderDetail() {
  const { id } = useParams()
  const { data: { store } } = useShopData()
  const [order, setOrder] = useState<Order | null>(null)
  const [error, setError] = useState(false)
  const [params] = useSearchParams()
  // Mercado Pago sends the customer back with ?payment_id=…&status=…; we never trust those, we only poll our API.
  const returned = params.has('payment_id') || params.has('collection_status') || params.has('order_id')
  const polls = useRef(0)

  const refresh = useCallback(() => api.post<Order>(`/public/orders/${id}/payment/refresh`).then(r => setOrder(r.data)), [id])
  useEffect(() => {
    api.get<Order>(`/public/orders/${id}`).then(r => {
      setOrder(r.data)
      if (stillOpen(r.data)) refresh().catch(() => {})
    }).catch(() => setError(true))
  }, [id, refresh])
  const waiting = order != null && stillOpen(order) && OPEN_PAY.includes(order.payment_status ?? '')
  useEffect(() => {
    if (!waiting || !returned) return
    const t = setInterval(() => { if (polls.current++ < 30) refresh().catch(() => {}) }, 5000)   // 2½ minutes
    return () => clearInterval(t)
  }, [waiting, returned, refresh])

  if (error) return <p className="text-center text-gray-400 py-16">No encontramos ese pedido. <Link to="/mis-pedidos" className="text-s7-neon">Ver mis pedidos</Link></p>
  if (!order) return <p className="text-center text-gray-400 py-16">Cargando…</p>

  const step = FLOW.indexOf(order.status as (typeof FLOW)[number])
  return (
    <div className="max-w-3xl mx-auto">
      <section className="relative s7-cut bg-gradient-to-br from-s7-wall/60 via-s7-night to-s7-ink border border-s7-line s7-crosshairs p-6 sm:p-10 grid sm:grid-cols-[1fr_auto] gap-6 items-center">
        <div>
          <p className="font-s7-mono text-xs tracking-[0.3em] uppercase text-s7-cyan mb-2">// pedido #{order.id}</p>
          <h1 className="text-3xl font-bold text-white">{order.status === 'cancelled' ? 'Pedido cancelado' : order.payment_status === 'paid' ? '¡Pedido pagado!' : '¡Pedido apartado!'}</h1>
          <p className="text-gray-300 mt-2">{STATUS[order.status]?.help}</p>
          <p className="mt-4 text-white">Recoges el <span className="font-semibold">{pickupLabel(order)}</span></p>
          {store.address && <p className="text-sm text-gray-400">{store.address}</p>}
        </div>
        <Mascot pose={order.status === 'cancelled' ? 'tableflip' : 'thumbsup'} className="w-36 sm:w-44 justify-self-center" />
      </section>

      <PaymentBox order={order} onChange={setOrder} returned={returned} />

      {order.status !== 'cancelled' && (
        <ol className="grid grid-cols-4 gap-1 mt-6">
          {FLOW.map((s, i) => (
            <li key={s} className={`border-t-2 pt-2 font-s7-mono text-[10px] uppercase tracking-widest ${i <= step ? 'border-s7-violet text-white' : 'border-s7-line text-gray-500'}`}>
              {STATUS[s].label}
            </li>
          ))}
        </ol>
      )}

      <section className="mt-6 s7-cut-sm bg-s7-panel border border-s7-line">
        <div className="divide-y divide-s7-line">
          {(order.items ?? []).map(i => (
            <div key={i.sku_id} className="flex justify-between gap-4 px-5 py-3 text-sm">
              <span className="text-white">{i.item_name} <span className="text-gray-500">×{i.quantity}</span></span>
              <span className="text-gray-300">{money(i.unit_price * i.quantity)}</span>
            </div>
          ))}
        </div>
        <div className="flex justify-between items-end px-5 py-4 border-t border-s7-line">
          <span className="text-gray-400 text-sm">{order.payment_status === 'paid' ? 'Total pagado' : order.payment_method === 'mercadopago' ? 'Total a pagar con Mercado Pago' : 'Total a pagar al recoger'} · IVA incluido</span>
          <span className="text-2xl font-bold text-white">{money(order.total)}</span>
        </div>
      </section>

      <div className="mt-6 flex flex-wrap gap-3 justify-between items-center">
        <Link to="/mis-pedidos" className="text-sm text-s7-neon hover:text-white">← Mis pedidos</Link>
        {store.whatsapp && (
          <a href={`https://wa.me/${store.whatsapp}?text=${encodeURIComponent(`Hola, tengo una pregunta sobre mi pedido #${order.id}`)}`}
             target="_blank" rel="noreferrer" className="s7-cut-sm border border-s7-cyan text-s7-cyan hover:bg-s7-cyan hover:text-s7-ink px-4 py-2 text-sm font-semibold">
            Preguntar por WhatsApp
          </a>
        )}
      </div>
    </div>
  )
}

export function MyOrders() {
  const [orders, setOrders] = useState<Order[] | null>(null)
  const { account, ready } = useSession()
  const loggedIn = Boolean(account)

  useEffect(() => {
    if (!ready) return
    if (loggedIn) api.get<Order[]>('/public/orders').then(r => setOrders(r.data)).catch(() => setOrders([]))
  }, [loggedIn, ready])

  return (
    <div className="max-w-3xl mx-auto">
      <p className="font-s7-mono text-xs tracking-[0.3em] uppercase text-s7-cyan mb-2">// tu cuenta</p>
      <h1 className="text-3xl font-bold text-white mb-6">Mis pedidos</h1>
      {!loggedIn ? (
        <p className="text-gray-400"><Link to="/entrar?from=/mis-pedidos" className="text-s7-neon">Entra</Link> para ver tus pedidos.</p>
      ) : orders === null ? (
        <p className="text-gray-400">Cargando…</p>
      ) : orders.length === 0 ? (
        <div className="s7-cut border border-dashed border-s7-line p-10 text-center">
          <img src="/brand/mascot-card.webp" alt="" className="w-32 mx-auto mb-4" />
          <p className="text-white font-semibold">Aún no tienes pedidos.</p>
          <Link to="/catalogo" className="text-sm text-s7-neon hover:text-white">Ir al catálogo →</Link>
        </div>
      ) : (
        <div className="space-y-2">
          {orders.map(o => (
            <Link key={o.id} to={`/mis-pedidos/${o.id}`}
                  className="flex items-center justify-between gap-4 s7-cut-sm bg-s7-panel/80 border border-s7-line hover:border-s7-violet p-4">
              <div>
                <p className="text-white font-semibold">Pedido #{o.id}</p>
                <p className="text-xs text-gray-400">Recoger: {pickupLabel(o)}</p>
              </div>
              <div className="text-right space-y-1">
                <Badge status={o.status} />
                {o.payment_status === 'paid' && <span className="ml-1 font-s7-mono text-[10px] uppercase tracking-widest px-2 py-1 bg-[#5dff9b] text-s7-ink">Pagado</span>}
                {o.payment_status === 'awaiting' && <span className="ml-1 font-s7-mono text-[10px] uppercase tracking-widest px-2 py-1 bg-s7-neon text-s7-ink">Pago pendiente</span>}
                <p className="text-white font-semibold">{money(o.total)}</p>
              </div>
            </Link>
          ))}
        </div>
      )}
    </div>
  )
}
