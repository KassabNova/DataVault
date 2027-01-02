import { useEffect, useState } from 'react'
import { Link, useNavigate } from 'react-router-dom'
import axios from 'axios'
import { api } from '../../services/api'
import { money } from '../../components/shop/data'
import { CartIcon } from '../../components/shop/icons'
import { useToast } from '../../components/Toast'
import { useCart, type CartItem } from './ShopCart'
import { useSession, type Account } from '../../app/session'

const HOURS = ['12:00', '13:00', '14:00', '15:00', '16:00', '17:00', '18:00', '19:00', '20:00', '21:00']
const DAY = new Intl.DateTimeFormat('es-MX', { weekday: 'short', day: 'numeric', month: 'short' })

/** The next `n` pickup days, starting tomorrow (orders need at least one day). */
function pickupDays(n = 7) {
  const out: { iso: string; label: string }[] = []
  const d = new Date()
  for (let i = 1; i <= n; i++) {
    const day = new Date(d.getFullYear(), d.getMonth(), d.getDate() + i)
    const iso = `${day.getFullYear()}-${String(day.getMonth() + 1).padStart(2, '0')}-${String(day.getDate()).padStart(2, '0')}`
    out.push({ iso, label: i === 1 ? 'Mañana' : DAY.format(day) })
  }
  return out
}

const errorText = (e: unknown) => {
  if (axios.isAxiosError(e)) {
    const d = e.response?.data?.detail
    return typeof d === 'string' ? d : d?.message ?? 'Algo salió mal'
  }
  return 'Algo salió mal'
}

export default function ShopCheckout() {
  const { items, removeItem, updateQty, clear, total } = useCart()
  const toast = useToast()
  const navigate = useNavigate()
  const days = pickupDays()
  const [pickupDate, setPickupDate] = useState(days[0].iso)
  const [pickupTime, setPickupTime] = useState('')
  const [notes, setNotes] = useState('')
  const [loading, setLoading] = useState(false)
  const [mp, setMp] = useState<{ mercadopago: boolean; max_installments: number; allow_cash: boolean; allow_spei: boolean } | null>(null)
  const [payOnline, setPayOnline] = useState(false)
  useEffect(() => { api.get('/public/payments/options').then(r => { setMp(r.data); setPayOnline(r.data.mercadopago) }).catch(() => setMp(null)) }, [])
  const { account, signIn } = useSession()
  const token = account ? 'session' : null
  const count = items.reduce((n, i) => n + i.quantity, 0)

  const placeOrder = async () => {
    if (!token) return
    setLoading(true)
    try {
      const { data } = await api.post('/public/orders', {
        items: items.map(i => ({ sku_id: i.id, quantity: i.quantity })),
        pickup_date: pickupDate, pickup_time: pickupTime || null, notes: notes || null, pay_online: payOnline,
      })
      clear()
      // Pay now: off to Mercado Pago's page; it sends the customer back to the order page.
      if (payOnline && data.payment?.checkout_url) window.location.assign(data.payment.checkout_url)
      else navigate(`/mis-pedidos/${data.id}`)
    } catch (e) {
      toast(errorText(e), 'error')
    } finally {
      setLoading(false)
    }
  }

  if (items.length === 0) {
    return (
      <div className="max-w-md mx-auto text-center py-16">
        <img src="/brand/mascot-card.webp" alt="" className="w-44 mx-auto mb-6 s7-float" />
        <h1 className="text-2xl font-bold text-white">Tu carrito está vacío</h1>
        <p className="text-gray-400 mt-2">Aparta cartas, sobres o accesorios y recógelos en tienda.</p>
        <Link to="/catalogo" className="inline-block mt-6 s7-cut-sm s7-glow bg-s7-violet hover:bg-s7-neon hover:text-s7-ink text-white font-semibold px-6 py-3">
          Ir al catálogo
        </Link>
      </div>
    )
  }

  return (
    <div>
      <div className="mb-6">
        <p className="font-s7-mono text-xs tracking-[0.3em] uppercase text-s7-cyan mb-2">// aparta y recoge</p>
        <h1 className="text-3xl font-bold text-white">Tu carrito</h1>
        <Steps current={token ? 2 : 1} />
      </div>
      <p className="text-xs text-gray-400 -mt-2 mb-4">Las cartas sueltas llevan su condición (NM, LP…): <Link to="/condiciones" className="text-s7-neon">¿qué significa cada una?</Link></p>

      <div className="grid lg:grid-cols-[1fr_380px] gap-6 items-start">
        <section className="space-y-2 min-w-0">
          {items.map(item => (
            <CartLine key={`${item.type}-${item.id}`} item={item}
                      onQty={q => updateQty(item.id, item.type, q)} onRemove={() => removeItem(item.id, item.type)} />
          ))}
          <Link to="/catalogo" className="inline-block pt-2 text-sm text-s7-neon hover:text-white">← Seguir comprando</Link>
        </section>

        <aside className="lg:sticky lg:top-36 s7-cut bg-s7-panel border border-s7-line p-5 space-y-5">
          <div className="space-y-1 text-sm">
            <div className="flex justify-between text-gray-400"><span>{count} {count === 1 ? 'artículo' : 'artículos'}</span><span>{money(total)}</span></div>
            <div className="flex justify-between text-gray-400"><span>Envío</span><span>Recoges en tienda</span></div>
            <div className="flex justify-between items-end pt-3 border-t border-s7-line">
              <span className="text-white font-semibold">Total</span>
              <span className="text-2xl font-bold text-white">{money(total)}</span>
            </div>
            <p className="text-[11px] text-gray-500 text-right">IVA incluido · {payOnline ? 'pagas ahora con Mercado Pago' : 'pagas al recoger'}</p>
          </div>

          {token ? (
            <>
              <div>
                <p className="font-s7-mono text-[10px] uppercase tracking-[0.25em] text-gray-500 mb-2">¿Cuándo pasas?</p>
                <div className="grid grid-cols-4 gap-1.5">
                  {days.map(d => (
                    <button key={d.iso} onClick={() => setPickupDate(d.iso)}
                            className={`text-xs px-1 py-2 border capitalize ${pickupDate === d.iso ? 'bg-s7-violet border-s7-violet text-white' : 'border-s7-line text-gray-300 hover:border-s7-neon'}`}>
                      {d.label}
                    </button>
                  ))}
                </div>
              </div>
              <div>
                <p className="font-s7-mono text-[10px] uppercase tracking-[0.25em] text-gray-500 mb-2">Hora aproximada</p>
                <select value={pickupTime} onChange={e => setPickupTime(e.target.value)}
                        className="w-full bg-s7-night border border-s7-line px-3 py-2 text-sm text-white">
                  <option value="">Cualquier hora</option>
                  {HOURS.map(h => <option key={h} value={h}>{h}</option>)}
                </select>
              </div>
              <div>
                <p className="font-s7-mono text-[10px] uppercase tracking-[0.25em] text-gray-500 mb-2">Notas</p>
                <input value={notes} onChange={e => setNotes(e.target.value)} placeholder="¿Algo que debamos saber?"
                       className="w-full bg-s7-night border border-s7-line focus:border-s7-violet outline-none px-3 py-2 text-sm text-white placeholder:text-gray-500" />
              </div>
              {mp?.mercadopago && (
                <div>
                  <p className="font-s7-mono text-[10px] uppercase tracking-[0.25em] text-gray-500 mb-2">¿Cómo pagas?</p>
                  <div className="space-y-1.5">
                    {([[true, 'Pagar ahora con Mercado Pago', `Tarjeta${mp.max_installments > 1 ? ` (hasta ${mp.max_installments} meses)` : ''}${mp.allow_cash ? ', OXXO' : ''}${mp.allow_spei ? ', transferencia SPEI' : ''} o tu saldo de Mercado Pago.`],
                      [false, 'Pagar al recoger', 'En tienda: efectivo, tarjeta o transferencia.']] as [boolean, string, string][]).map(([v, title, help]) => (
                      <label key={String(v)} className={`flex gap-2 items-start border px-3 py-2 cursor-pointer ${payOnline === v ? 'border-s7-violet bg-s7-violet/20' : 'border-s7-line hover:border-s7-neon'}`}>
                        <input type="radio" name="pay" checked={payOnline === v} onChange={() => setPayOnline(v)} className="mt-1 accent-[#8b5cf6]" />
                        <span><span className="block text-sm text-white">{title}</span><span className="block text-[11px] text-gray-400">{help}</span></span>
                      </label>
                    ))}
                  </div>
                </div>
              )}
              <button onClick={placeOrder} disabled={loading}
                      className="w-full s7-cut-sm s7-glow bg-s7-violet hover:bg-s7-neon hover:text-s7-ink text-white font-semibold py-3 disabled:opacity-50">
                {loading ? (payOnline ? 'Abriendo Mercado Pago…' : 'Apartando…') : payOnline ? 'Pagar y apartar' : 'Apartar pedido'}
              </button>
              <p className="text-[11px] text-gray-500 text-center">{payOnline
                ? `Te llevamos a Mercado Pago para pagar y regresas aquí.${mp?.allow_cash || mp?.allow_spei ? ' Si pagas en OXXO o transferencia, apartamos tus artículos mientras se acredita.' : ''}`
                : 'Guardamos tus artículos hasta el día de recogida.'}</p>
            </>
          ) : (
            <AuthForm onDone={acc => { signIn(acc); toast('¡Listo! Ya puedes apartar tu pedido') }} />
          )}
        </aside>
      </div>
    </div>
  )
}

function Steps({ current }: { current: number }) {
  const steps = ['Carrito', 'Tu cuenta', 'Recoger en tienda']
  return (
    <ol className="mt-4 flex flex-wrap gap-2 font-s7-mono text-[10px] uppercase tracking-widest">
      {steps.map((s, i) => (
        <li key={s} className={`px-2 py-1 border ${i <= current ? 'border-s7-violet text-white bg-s7-violet/30' : 'border-s7-line text-gray-500'}`}>
          {i + 1} · {s}
        </li>
      ))}
    </ol>
  )
}

function CartLine({ item, onQty, onRemove }: { item: CartItem; onQty: (q: number) => void; onRemove: () => void }) {
  return (
    <div className="flex items-center gap-4 s7-cut-sm bg-s7-panel/80 border border-s7-line p-3">
      {item.image_url
        ? <img src={item.image_url} alt="" className={`${item.type === 'card' ? 'w-14' : 'w-16 h-16 object-contain'} shrink-0`} />
        : <div className="w-14 h-20 shrink-0 bg-s7-night border border-s7-line flex items-center justify-center text-s7-neon"><CartIcon className="w-5 h-5" /></div>}
      <div className="flex-1 min-w-0">
        <p className="text-white text-sm leading-snug line-clamp-2">{item.name}</p>
        <p className="font-s7-mono text-[10px] uppercase tracking-wider text-gray-400 mt-0.5">
          {item.type === 'card' ? `${item.condition ?? 'NM'} · single` : 'producto'} · {money(item.price)} c/u
        </p>
        {item.quantity >= item.max_qty && <p className="font-s7-mono text-[10px] uppercase text-s7-pink">Es todo lo disponible</p>}
      </div>
      <div className="flex items-center border border-s7-line">
        <button onClick={() => onQty(item.quantity - 1)} disabled={item.quantity <= 1} aria-label="Quitar uno"
                className="w-8 h-8 text-gray-300 hover:text-white disabled:opacity-30">−</button>
        <span className="w-8 text-center text-white text-sm">{item.quantity}</span>
        <button onClick={() => onQty(item.quantity + 1)} disabled={item.quantity >= item.max_qty} aria-label="Agregar uno"
                className="w-8 h-8 text-gray-300 hover:text-white disabled:opacity-30">+</button>
      </div>
      <span className="w-24 text-right text-white font-semibold hidden sm:block">{money(item.price * item.quantity)}</span>
      <button onClick={onRemove} aria-label={`Quitar ${item.name}`} className="text-gray-500 hover:text-s7-pink px-1">✕</button>
    </div>
  )
}

function AuthForm({ onDone }: { onDone: (account: Account) => void }) {
  const toast = useToast()
  const [mode, setMode] = useState<'login' | 'register'>('login')
  const [form, setForm] = useState({ email: '', password: '', name: '' })
  const [busy, setBusy] = useState(false)
  const field = 'w-full bg-s7-night border border-s7-line focus:border-s7-violet outline-none px-3 py-2 text-sm text-white placeholder:text-gray-500'

  const submit = async (e: React.FormEvent) => {
    e.preventDefault()
    setBusy(true)
    try {
      const body = mode === 'login' ? { email: form.email, password: form.password } : form
      const { data } = await api.post(mode === 'login' ? '/public/auth/login' : '/public/auth/register', body)
      onDone(data.account)
    } catch (err) {
      toast(errorText(err), 'error')
    } finally {
      setBusy(false)
    }
  }

  return (
    <form onSubmit={submit} className="space-y-3">
      <p className="text-white font-semibold">{mode === 'login' ? 'Entra para apartar' : 'Crea tu cuenta'}</p>
      <p className="text-xs text-gray-400">Así te avisamos del pedido y acumulas puntos en cada compra.</p>
      {mode === 'register' && <input required placeholder="Tu nombre" value={form.name} onChange={e => setForm(f => ({ ...f, name: e.target.value }))} className={field} />}
      <input required type="email" placeholder="Correo" value={form.email} onChange={e => setForm(f => ({ ...f, email: e.target.value }))} className={field} />
      <input required type="password" placeholder="Contraseña" value={form.password} onChange={e => setForm(f => ({ ...f, password: e.target.value }))} className={field} />
      <button disabled={busy} className="w-full s7-cut-sm bg-s7-violet hover:bg-s7-neon hover:text-s7-ink text-white font-semibold py-2.5 disabled:opacity-50">
        {busy ? '…' : mode === 'login' ? 'Entrar' : 'Crear cuenta'}
      </button>
      <button type="button" onClick={() => setMode(m => (m === 'login' ? 'register' : 'login'))} className="w-full text-xs text-s7-neon hover:text-white">
        {mode === 'login' ? '¿Primera vez? Crea tu cuenta' : 'Ya tengo cuenta'}
      </button>
    </form>
  )
}
