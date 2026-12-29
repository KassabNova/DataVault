import { useEffect, useState } from 'react'
import { Link, useParams } from 'react-router-dom'
import { api } from '../../services/api'
import { money, useShopData } from '../../components/shop/data'
import { useSession } from '../../app/session'
import { Mascot } from '../../components/Mascot'

interface OrderLine { sku_id: number; item_name: string; quantity: number; unit_price: number }
interface Order {
  id: number; status: string; total: number; pickup_date: string; pickup_time: string | null
  notes: string | null; created_at: string | null; items?: OrderLine[]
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

  useEffect(() => {
    api.get<Order>(`/public/orders/${id}`).then(r => setOrder(r.data)).catch(() => setError(true))
  }, [id])

  if (error) return <p className="text-center text-gray-400 py-16">No encontramos ese pedido. <Link to="/shop/orders" className="text-s7-neon">Ver mis pedidos</Link></p>
  if (!order) return <p className="text-center text-gray-400 py-16">Cargando…</p>

  const step = FLOW.indexOf(order.status as (typeof FLOW)[number])
  return (
    <div className="max-w-3xl mx-auto">
      <section className="relative s7-cut bg-gradient-to-br from-s7-wall/60 via-s7-night to-s7-ink border border-s7-line s7-crosshairs p-6 sm:p-10 grid sm:grid-cols-[1fr_auto] gap-6 items-center">
        <div>
          <p className="font-s7-mono text-xs tracking-[0.3em] uppercase text-s7-cyan mb-2">// pedido #{order.id}</p>
          <h1 className="text-3xl font-bold text-white">{order.status === 'cancelled' ? 'Pedido cancelado' : '¡Pedido apartado!'}</h1>
          <p className="text-gray-300 mt-2">{STATUS[order.status]?.help}</p>
          <p className="mt-4 text-white">Recoges el <span className="font-semibold">{pickupLabel(order)}</span></p>
          {store.address && <p className="text-sm text-gray-400">{store.address}</p>}
        </div>
        <Mascot pose={order.status === 'cancelled' ? 'tableflip' : 'thumbsup'} className="w-36 sm:w-44 justify-self-center" />
      </section>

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
          <span className="text-gray-400 text-sm">Total a pagar al recoger · IVA incluido</span>
          <span className="text-2xl font-bold text-white">{money(order.total)}</span>
        </div>
      </section>

      <div className="mt-6 flex flex-wrap gap-3 justify-between items-center">
        <Link to="/shop/orders" className="text-sm text-s7-neon hover:text-white">← Mis pedidos</Link>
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
        <p className="text-gray-400"><Link to="/entrar?from=/shop/orders" className="text-s7-neon">Entra</Link> para ver tus pedidos.</p>
      ) : orders === null ? (
        <p className="text-gray-400">Cargando…</p>
      ) : orders.length === 0 ? (
        <div className="s7-cut border border-dashed border-s7-line p-10 text-center">
          <img src="/brand/mascot-card.webp" alt="" className="w-32 mx-auto mb-4" />
          <p className="text-white font-semibold">Aún no tienes pedidos.</p>
          <Link to="/shop/catalog" className="text-sm text-s7-neon hover:text-white">Ir al catálogo →</Link>
        </div>
      ) : (
        <div className="space-y-2">
          {orders.map(o => (
            <Link key={o.id} to={`/shop/orders/${o.id}`}
                  className="flex items-center justify-between gap-4 s7-cut-sm bg-s7-panel/80 border border-s7-line hover:border-s7-violet p-4">
              <div>
                <p className="text-white font-semibold">Pedido #{o.id}</p>
                <p className="text-xs text-gray-400">Recoger: {pickupLabel(o)}</p>
              </div>
              <div className="text-right space-y-1">
                <Badge status={o.status} />
                <p className="text-white font-semibold">{money(o.total)}</p>
              </div>
            </Link>
          ))}
        </div>
      )}
    </div>
  )
}
