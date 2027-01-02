// POS (E1 task 8): one ticket for singles, sealed, drinks, snacks, services.
import { useCallback, useEffect, useMemo, useRef, useState } from 'react'
import { useSearchParams } from 'react-router-dom'
import { api } from '../../services/api'
import { formatMXN, parseMXN } from '../../services/money'
import { playSuccess } from '../../services/sound'
import { useConfirm } from '../../components/ConfirmDialog'
import { useToast } from '../../components/Toast'
import {
  addCustom, addEntry, addSku, CartError, EMPTY_CART, lineDiscountCents, loadCart, priceWarning, removeLine, salePayload,
  STORAGE_KEY, totalBeforePoints, totals, updateLine, type Cart, type CartLine, type Discount, type PaymentDraft, type SkuLike,
} from './cart'
import { CardPickDialog, type CatalogCard } from './CardPickDialog'
import { PaymentDialog } from './PaymentDialog'
import type { ReceiptData } from './Receipt'
import { ReceiptModal } from './ReceiptModal'
import { ReturnDialog } from './ReturnDialog'
import { Modal, ShiftBar, type ShiftReport } from './ShiftBar'
import { errorText } from './util'
import { CustomerPicker, type CustomerHit } from '../../components/CustomerPicker'
import { displayPoints, earn, maxRedeem } from '../../services/points'

interface LoyaltyRules { cash_bonus_bp: number; cap_cents: number; redeem_step: number; redeem_max_pct: number; confirm_above_cents: number; rates_bp: Record<string, number> }

interface SearchResult { skus: (SkuLike & { quantity: number })[]; cards: CatalogCard[] }
interface Category { id: string; name: string; default_tax_category_id: string }


export default function Pos() {
  const toast = useToast()
  const confirm = useConfirm()
  const [cart, setCartState] = useState<Cart>(() => loadCart(localStorage.getItem(STORAGE_KEY)))
  const [shift, setShift] = useState<ShiftReport | null>(null)
  const [q, setQ] = useState('')
  const [quick, setQuick] = useState<SkuLike[]>([])
  const [cats, setCats] = useState<Category[]>([])
  const [taxes, setTaxes] = useState<Record<string, number>>({})
  const [dialog, setDialog] = useState<'pay' | 'custom' | 'discount' | 'return' | 'redeem' | 'ludoteca' | 'entries' | null>(null)
  // Ludoteca (E10 R3): the access SKU × people plus the included drink at $0; the visit opens when the sale goes through.
  const [visit, setVisit] = useState<{ people: number; table: string } | null>(null)
  const [params, setParams] = useSearchParams()
  const [entryFor, setEntryFor] = useState<number | null>(null)
  /* eslint-disable react-hooks/set-state-in-effect -- one-shot: open a dialog from a link, then clear the query */
  useEffect(() => {
    if (params.get('ludoteca')) { setDialog('ludoteca'); setParams({}, { replace: true }) }
    if (params.get('torneo')) { setEntryFor(Number(params.get('torneo'))); setDialog('entries'); setParams({}, { replace: true }) }
  }, [params, setParams])
  /* eslint-enable react-hooks/set-state-in-effect */
  const [rules, setRules] = useState<LoyaltyRules | null>(null)
  const [redeemCode, setRedeemCode] = useState<string | null>(null)
  const [pick, setPick] = useState<CatalogCard | null>(null)
  const [editing, setEditing] = useState<CartLine | null>(null)
  const [receipt, setReceipt] = useState<ReceiptData | null>(null)
  const [busy, setBusy] = useState(false)
  const searchRef = useRef<HTMLInputElement>(null)

  const setCart = useCallback((next: Cart) => { setCartState(next); localStorage.setItem(STORAGE_KEY, JSON.stringify(next)) }, [])
  const t = useMemo(() => totals(cart), [cart])

  const refreshShift = useCallback(() => api.get('/shifts/current').then(r => setShift(r.data.shift)).catch(() => {}), [])
  useEffect(() => {
    refreshShift()
    api.get('/skus', { params: { quick: true, per_page: 40 } }).then(r => setQuick(r.data.items)).catch(() => {})
    api.get<Category[]>('/sku-categories').then(r => setCats(r.data)).catch(() => {})
    api.get<LoyaltyRules>('/loyalty/rules').then(r => setRules(r.data)).catch(() => {})
    api.get<{ id: string; rate_bp: number }[]>('/tax-categories').then(r => setTaxes(Object.fromEntries(r.data.map(x => [x.id, x.rate_bp])))).catch(() => {})
  }, [refreshShift])

  const add = useCallback((sku: SkuLike, qty = 1) => {
    try { setCart(addSku(cart, sku, qty)); setQ(''); searchRef.current?.focus() } catch (e) {
      toast(e instanceof CartError ? e.message : 'No se pudo agregar', 'error')
    }
  }, [cart, setCart, toast])

  // Search as you type (results are keyed by the query they answer).
  const [found, setFound] = useState<{ q: string; data: SearchResult } | null>(null)
  const results = q.trim().length >= 2 && found?.q === q.trim() ? found.data : null
  useEffect(() => {
    const term = q.trim()
    if (term.length < 2) return
    const timer = setTimeout(() => {
      api.get<SearchResult>('/skus/search', { params: { q: term } }).then(r => setFound({ q: term, data: r.data })).catch(() => {})
    }, 250)
    return () => clearTimeout(timer)
  }, [q])

  const lookup = useCallback(async (code: string) => {
    try { const { data } = await api.get('/skus/lookup', { params: { code } }); add(data) } catch { toast(`No hay producto con el código ${code}`, 'error') }
  }, [add, toast])

  // Barcode scanners type fast and end with Enter, wherever the focus is.
  useEffect(() => {
    let buffer = ''
    let timer: ReturnType<typeof setTimeout>
    const onKey = (e: KeyboardEvent) => {
      const inField = e.target instanceof HTMLInputElement || e.target instanceof HTMLTextAreaElement || e.target instanceof HTMLSelectElement
      if (e.key === 'F2') { e.preventDefault(); searchRef.current?.focus(); return }
      if (e.key === 'F8') { e.preventDefault(); if (cart.lines.length && !dialog) setDialog('pay'); return }
      if (e.key === 'Escape' && !dialog && !pick && !editing && !receipt && cart.lines.length && !inField) {
        confirm({ message: '¿Vaciar el ticket?', danger: true, confirmText: 'Vaciar' }).then(ok => ok && setCart(EMPTY_CART))
        return
      }
      if (inField) return
      if (e.key === 'Enter' && buffer.length > 3) { e.preventDefault(); lookup(buffer); buffer = '' }
      else if (e.key.length === 1) { buffer += e.key; clearTimeout(timer); timer = setTimeout(() => { buffer = '' }, 100) }
    }
    window.addEventListener('keydown', onKey)
    return () => window.removeEventListener('keydown', onKey)
  }, [cart.lines.length, dialog, pick, editing, receipt, confirm, lookup, setCart])

  const onSearchEnter = () => {
    const exact = results?.skus.find(s => s.code?.toUpperCase() === q.trim().toUpperCase())
    if (exact) add(exact)
    else if (results?.skus.length === 1 && !results.cards.length) add(results.skus[0])
    else if (q.trim().length >= 4 && !results?.skus.length) lookup(q.trim())
  }

  const complete = async (payments: PaymentDraft[]) => {
    setBusy(true)
    try {
      const { data } = await api.post('/sales', { ...salePayload(cart, payments), ...(redeemCode ? { redeem_code: redeemCode } : {}) })
      setRedeemCode(null)
      if (visit) {
        await api.post('/library/visits', { people: visit.people, table_label: visit.table || null, customer_id: cart.customer?.id ?? null })
          .then(r => api.patch(`/library/visits/${r.data.id}`, { sale_id: data.id })).then(() => toast(`Visita de ludoteca abierta${visit.table ? ` · ${visit.table}` : ''}`))
          .catch(() => toast('La venta se registró, pero no se pudo abrir la visita; ábrela en Ludoteca', 'error'))
        setVisit(null)
      }
      playSuccess()
      setCart(EMPTY_CART); setDialog(null)
      const r = await api.get<ReceiptData>(`/sales/${data.id}/receipt`)
      setReceipt(r.data)
      refreshShift()
    } catch (e) {
      const detail = (e as { response?: { data?: { detail?: { code?: string; actual?: number } } } }).response?.data?.detail
      if (detail?.code === 'no_open_shift') { setDialog(null); refreshShift() }
      toast(errorText(e), 'error')
    } finally { setBusy(false) }
  }

  const shiftOpen = Boolean(shift)
  return (
    <div className="p-4 lg:p-6 h-full">
      <div className="flex flex-wrap items-center gap-3 mb-3">
        <h1 className="text-2xl font-bold mr-auto">Caja</h1>
        <button onClick={() => setDialog('ludoteca')} className="text-sm border dark:border-gray-700 rounded px-3 py-1 hover:border-indigo-500">🎲 Ludoteca{visit ? ` · ${visit.people}` : ''}</button>
        <button onClick={() => { setEntryFor(null); setDialog('entries') }} className="text-sm border dark:border-gray-700 rounded px-3 py-1 hover:border-indigo-500">🏆 Inscripciones</button>
        <button onClick={() => setDialog('return')} className="text-sm text-indigo-600 hover:underline">Devolución</button>
      </div>
      <ShiftBar shift={shift} onChange={s => { setShift(s); if (!s) refreshShift() }} />

      <div className="grid lg:grid-cols-[1fr_420px] gap-4 mt-4">
        {/* Left: search and quick buttons */}
        <section className="min-w-0">
          <div className="relative">
            <input ref={searchRef} autoFocus value={q} onChange={e => setQ(e.target.value)} onKeyDown={e => e.key === 'Enter' && onSearchEnter()}
                   placeholder="Buscar carta, producto, código o escanear (F2)"
                   className="w-full bg-white dark:bg-gray-800 border dark:border-gray-700 rounded px-4 py-3 text-lg" />
            {results && (
              <div className="absolute z-20 left-0 right-0 mt-1 bg-white dark:bg-gray-800 border dark:border-gray-700 rounded shadow-xl max-h-[60vh] overflow-y-auto">
                {results.skus.map(s => (
                  <button key={s.id} onClick={() => add(s)} className="w-full flex items-center gap-3 px-3 py-2 text-left hover:bg-gray-100 dark:hover:bg-gray-700">
                    {s.image_url ? <img src={s.image_url} alt="" className="w-8 h-11 object-cover rounded" /> : <span className="w-8 h-11" />}
                    <span className="flex-1 min-w-0">
                      <span className="block truncate">{s.name}</span>
                      <span className="block text-xs text-gray-500">{s.code} · {s.tracked ? `${s.sellable} disp.` : 'sin inventario'}</span>
                    </span>
                    <span className="font-semibold">{formatMXN(s.shelf_price_cents)}</span>
                  </button>
                ))}
                {results.cards.length > 0 && (
                  <p className="px-3 pt-2 pb-1 text-[10px] uppercase tracking-widest text-gray-500">Catálogo (sin existencias registradas)</p>
                )}
                {results.cards.map(c => (
                  <button key={c.id} onClick={() => setPick(c)} className="w-full flex items-center gap-3 px-3 py-2 text-left hover:bg-gray-100 dark:hover:bg-gray-700">
                    {c.image_url ? <img src={c.image_url} alt="" className="w-8 h-11 object-cover rounded" /> : <span className="w-8 h-11" />}
                    <span className="flex-1 min-w-0">
                      <span className="block truncate">{c.name}</span>
                      <span className="block text-xs text-gray-500">{c.set_id.split(':').pop()?.toUpperCase()} #{c.collector_number.replace(/#\d+$/, '')}</span>
                    </span>
                    <span className="text-xs text-indigo-600">Vender…</span>
                  </button>
                ))}
                {!results.skus.length && !results.cards.length && <p className="px-3 py-3 text-sm text-gray-500">Sin resultados. Usa “Artículo libre” para cobrar algo que no está registrado.</p>}
              </div>
            )}
          </div>

          <div className="grid grid-cols-3 sm:grid-cols-4 xl:grid-cols-6 gap-2 mt-4">
            {quick.map(s => (
              <button key={s.id} onClick={() => add(s)}
                      className="bg-white dark:bg-gray-800 border dark:border-gray-700 hover:border-indigo-500 rounded p-3 text-left min-h-20 flex flex-col justify-between">
                <span className="text-sm leading-tight line-clamp-2">{s.name}</span>
                <span className="text-sm font-bold">{formatMXN(s.shelf_price_cents, { round: (s.shelf_price_cents ?? 0) % 100 === 0 })}</span>
              </button>
            ))}
            <button onClick={() => setDialog('custom')} className="border-2 border-dashed dark:border-gray-700 hover:border-indigo-500 rounded p-3 min-h-20 text-sm text-gray-500">
              + Artículo libre
            </button>
          </div>
          {quick.length === 0 && <p className="text-xs text-gray-500 mt-2">Marca productos como “botón rápido” (bebidas, snacks, entradas) para verlos aquí.</p>}
        </section>

        {/* Right: the ticket */}
        <aside className="bg-white dark:bg-gray-800 border dark:border-gray-700 rounded flex flex-col lg:sticky lg:top-4 max-h-[calc(100vh-10rem)]">
          <div className="px-4 py-3 border-b dark:border-gray-700 flex items-center justify-between">
            <span className="font-semibold">Ticket {cart.lines.length ? `· ${cart.lines.reduce((n, l) => n + l.quantity, 0)} art.` : ''}</span>
            {cart.lines.length > 0 && (
              <button onClick={async () => (await confirm({ message: '¿Vaciar el ticket?', danger: true, confirmText: 'Vaciar' })) && setCart(EMPTY_CART)}
                      className="text-xs text-gray-500 hover:text-red-500">Vaciar (Esc)</button>
            )}
          </div>
          <div className="px-4 py-2 border-b dark:border-gray-700">
            <CustomerPicker value={cart.customer ? { ...cart.customer, email: '', phone: null, points: displayPoints(cart.customer.points_cents) } : null}
                            onChange={(c: CustomerHit | null) => { setRedeemCode(null); setCart({ ...cart, customer: c && { id: c.id, name: c.name, code: c.code, credit_cents: c.credit_cents, points_cents: c.points_cents }, pointsRedeem: 0 }) }} />
          </div>
          <ul className="flex-1 overflow-y-auto divide-y dark:divide-gray-700">
            {cart.lines.length === 0 && <li className="p-8 text-center text-sm text-gray-500">Escanea o busca para empezar.</li>}
            {cart.lines.map((l, i) => {
              const disc = lineDiscountCents(l)
              return (
                <li key={l.key} className="px-4 py-2">
                  <div className="flex gap-2">
                    <button onClick={() => setEditing(l)} className="flex-1 min-w-0 text-left">
                      <span className="block text-sm truncate">{l.description}</span>
                      <span className="block text-xs text-gray-500">
                        {[l.meta?.condition, l.meta?.language?.toUpperCase(), l.meta?.finish === 'foil' ? 'Foil' : null, l.sku_id === null ? 'libre' : null].filter(Boolean).join(' · ')}
                        {(l.meta?.locations?.length ?? 0) > 0 && (
                          <select value={l.location_id ?? ''} onClick={e => e.stopPropagation()} title="De dónde sale la carta"
                            onChange={e => setCart({ ...cart, lines: cart.lines.map(x => x.key === l.key ? { ...x, location_id: e.target.value ? Number(e.target.value) : null } : x) })}
                            className="ml-2 text-[11px] bg-transparent border dark:border-gray-700 rounded px-1">
                            <option value="">📍 {l.meta!.locations!.map(x => `${x.code}×${x.qty}`).join(' · ')}</option>
                            {l.meta!.locations!.map(x => <option key={x.location_id} value={x.location_id}>de {x.code}{x.label ? ` (${x.label})` : ''} · {x.qty}</option>)}
                          </select>
                        )}
                        {' '}{formatMXN(l.unit_shelf_cents)} c/u{disc > 0 ? ` · −${formatMXN(disc)}` : ''}
                        {l.shelf_cents !== null && l.unit_shelf_cents !== l.shelf_cents ? ' · precio cambiado' : ''}
                      </span>
                    </button>
                    <div className="flex items-center border dark:border-gray-700 rounded h-8">
                      <button onClick={() => setCart(l.quantity > 1 ? updateLine(cart, l.key, { quantity: l.quantity - 1 }) : removeLine(cart, l.key))} className="w-7">−</button>
                      <span className="w-6 text-center text-sm">{l.quantity}</span>
                      <button onClick={() => { try { setCart(updateLine(cart, l.key, { quantity: l.quantity + 1 })) } catch (e) { toast((e as Error).message, 'error') } }}
                              disabled={l.max !== null && l.quantity >= l.max} className="w-7 disabled:opacity-30">+</button>
                    </div>
                    <span className="w-20 text-right text-sm font-semibold">{formatMXN(t.lines[i]?.total_cents ?? 0)}</span>
                  </div>
                </li>
              )
            })}
          </ul>
          <div className="border-t dark:border-gray-700 px-4 py-3 space-y-1 text-sm">
            <Row k="Subtotal" v={formatMXN(t.subtotal_cents)} />
            <button onClick={() => setDialog('discount')} disabled={!cart.lines.length} className="w-full flex justify-between text-indigo-600 disabled:text-gray-400">
              <span>Descuento{cart.ticketDiscount ? ` (${cart.ticketDiscount.kind === 'percent' ? `${cart.ticketDiscount.value / 100}%` : 'monto'})` : ''}</span>
              <span>{t.discount_cents - (cart.pointsRedeem ?? 0) ? `−${formatMXN(t.discount_cents - (cart.pointsRedeem ?? 0))}` : 'Agregar'}</span>
            </button>
            {cart.customer && rules && (() => {
              const max = maxRedeem(totalBeforePoints(cart), cart.customer.points_cents, rules.redeem_step, rules.redeem_max_pct)
              return (cart.pointsRedeem || max > 0) ? (
                <button onClick={() => setDialog('redeem')} className="w-full flex justify-between text-amber-400">
                  <span>Puntos canjeados</span><span>{cart.pointsRedeem ? `−${formatMXN(cart.pointsRedeem)}` : `Canjear (hasta ${max / 100})`}</span>
                </button>
              ) : null
            })()}
            {Object.entries(t.tax_by_rate).map(([rate, b]) => (
              <Row key={rate} k={`IVA ${Number(rate) / 100}% incluido`} v={formatMXN(b.tax)} muted />
            ))}
            <div className="flex justify-between items-end pt-2">
              <span className="font-semibold">Total</span>
              <span className="text-3xl font-bold">{formatMXN(t.total_cents)}</span>
            </div>
            {cart.customer && rules && t.lines.length > 0 && (
              <p className="text-xs text-gray-500 text-right">
                Gana ≈ {displayPoints(earn(t.lines.map(l => l.total_cents), cart.lines.map(l => rules.rates_bp[l.category_id] ?? 0), 0, 0, 0, rules.cap_cents).total)} puntos
                {rules.cash_bonus_bp > 0 && ` (+${rules.cash_bonus_bp / 100} % si paga en efectivo)`}
              </p>
            )}
            <button onClick={() => setDialog('pay')} disabled={!cart.lines.length}
                    className="w-full mt-2 bg-green-600 hover:bg-green-700 disabled:opacity-40 text-white font-bold rounded py-4 text-lg">
              Cobrar (F8)
            </button>
          </div>
        </aside>
      </div>

      {dialog === 'pay' && <PaymentDialog total={t.total_cents} shiftOpen={shiftOpen} busy={busy} creditCents={cart.customer?.credit_cents ?? 0} onPay={complete} onClose={() => setDialog(null)} onShiftOpened={setShift} />}
      {dialog === 'redeem' && cart.customer && rules && (
        <RedeemDialog customer={cart.customer} rules={rules} max={maxRedeem(totalBeforePoints(cart), cart.customer.points_cents, rules.redeem_step, rules.redeem_max_pct)}
                      current={cart.pointsRedeem ?? 0} onClose={() => setDialog(null)}
                      onApply={(cents, code) => { setRedeemCode(code); setCart({ ...cart, pointsRedeem: cents }); setDialog(null) }} />
      )}
      {dialog === 'custom' && (
        <CustomLineDialog cats={cats} taxes={taxes} onClose={() => setDialog(null)}
                          onAdd={(d, p, c, r, n) => { setCart(addCustom(cart, d, p, c, r, n)); setDialog(null) }} />
      )}
      {dialog === 'discount' && (
        <DiscountDialog title="Descuento al ticket" initial={cart.ticketDiscount} onClose={() => setDialog(null)}
                        onApply={d => { setCart({ ...cart, ticketDiscount: d }); setDialog(null) }} />
      )}
      {dialog === 'ludoteca' && <LudotecaDialog onClose={() => setDialog(null)} onAdd={async (people, table) => {
        try {
          const { data } = await api.get('/library/pos-info')
          let c = addSku(cart, data.access, people)
          if (data.drink) {
            try {
              c = addSku(c, data.drink, people)
              const line = c.lines.find(l => l.sku_id === data.drink.id)!
              c = updateLine(c, line.key, { discount: { kind: 'percent', value: 10000 } })
            } catch (e) { toast(`Sin ${data.drink.name} en existencia: cóbralo sin bebida o cámbiala (${(e as Error).message})`, 'error') }
          }
          setCart(c); setVisit({ people, table }); setDialog(null)
        } catch (e) { toast(errorText(e), 'error') }
      }} />}
      {dialog === 'entries' && <EntriesDialog only={entryFor} inCart={new Set(cart.lines.map(l => l.tournament_player_id).filter(Boolean) as number[])}
        onClose={() => setDialog(null)} onAdd={(entry, players) => {
          let c = cart
          for (const p of players) c = addEntry(c, entry, p)
          setCart(c); setDialog(null); toast(`${players.length} ${players.length === 1 ? 'inscripción' : 'inscripciones'} en el ticket`)
        }} />}
      {dialog === 'return' && <ReturnDialog shiftOpen={shiftOpen} onClose={() => setDialog(null)} onDone={() => { setDialog(null); refreshShift() }} />}
      {pick && <CardPickDialog card={pick} onClose={() => setPick(null)} onAdd={(sku, n) => { add(sku, n); setPick(null) }} />}
      {editing && (
        <LineDialog line={editing} onClose={() => setEditing(null)} confirm={confirm}
                    onSave={patch => { try { setCart(updateLine(cart, editing.key, patch)); setEditing(null) } catch (e) { toast((e as Error).message, 'error') } }}
                    onRemove={() => { setCart(removeLine(cart, editing.key)); setEditing(null) }} />
      )}
      {receipt && (
        <ReceiptModal data={receipt} closeLabel="Nueva venta" onClose={() => { setReceipt(null); searchRef.current?.focus() }}>
          <div className="text-center mb-3">
            <p className="text-sm text-gray-500">Total {formatMXN(receipt.sale.total_cents)}</p>
            {receipt.sale.change_cents > 0 && <p className="text-3xl font-bold text-green-600">Cambio {formatMXN(receipt.sale.change_cents)}</p>}
          </div>
        </ReceiptModal>
      )}
    </div>
  )
}

function RedeemDialog({ customer, rules, max, current, onApply, onClose }: {
  customer: { id: number; name: string; points_cents: number }; rules: LoyaltyRules; max: number; current: number
  onApply: (cents: number, code: string | null) => void; onClose: () => void
}) {
  const toast = useToast()
  const step = rules.redeem_step * 100
  const [cents, setCents] = useState(current || Math.min(max, step))
  const [code, setCode] = useState('')
  const [sent, setSent] = useState(false)
  const needsCode = cents > rules.confirm_above_cents
  const options = Array.from({ length: Math.floor(max / step) }, (_, i) => (i + 1) * step)
  const send = async () => {
    try { const { data } = await api.post(`/customers/${customer.id}/redeem-code`); setSent(true); toast(`Código enviado a ${data.sent_to}`) } catch (e) { toast(errorText(e), 'error') }
  }
  return (
    <Modal title={`Canjear puntos · ${customer.name}`} onClose={onClose}>
      <p className="text-sm text-gray-500 mb-3">Tiene {displayPoints(customer.points_cents)} puntos. 1 punto = $1, como descuento al ticket (el IVA se calcula sobre el total con descuento). Máximo {rules.redeem_max_pct} % del ticket.</p>
      <div className="flex flex-wrap gap-2 mb-3">
        {options.map(o => (
          <button key={o} onClick={() => setCents(o)} className={`px-3 py-2 rounded border dark:border-gray-700 text-sm ${cents === o ? 'bg-indigo-600 text-white border-indigo-600' : ''}`}>{o / 100}</button>
        ))}
        {options.length === 0 && <p className="text-sm text-amber-400">No le alcanzan los puntos para canjear en este ticket.</p>}
      </div>
      {needsCode && (
        <div className="bg-amber-500/10 border border-amber-500/30 rounded p-3 mb-3 text-sm">
          <p className="mb-2">Más de {rules.confirm_above_cents / 100} puntos: pide el código que le llega al cliente por correo.</p>
          <div className="flex gap-2">
            <button onClick={send} className="border dark:border-gray-700 rounded px-3 py-2 text-sm">{sent ? 'Reenviar código' : 'Enviar código'}</button>
            <input value={code} onChange={e => setCode(e.target.value.replace(/\D/g, '').slice(0, 6))} inputMode="numeric" placeholder="6 dígitos"
                   className="flex-1 bg-gray-50 dark:bg-gray-900 border dark:border-gray-700 rounded px-3 py-2 tracking-widest" />
          </div>
        </div>
      )}
      <div className="flex gap-2">
        {current > 0 && <button onClick={() => onApply(0, null)} className="border dark:border-gray-700 rounded px-4 py-2 text-sm">Quitar canje</button>}
        <button disabled={!options.length || (needsCode && code.length !== 6)} onClick={() => onApply(cents, needsCode ? code : null)}
                className="flex-1 bg-indigo-600 hover:bg-indigo-700 text-white font-semibold rounded py-2 disabled:opacity-50">Canjear {cents / 100} puntos (−{formatMXN(cents)})</button>
      </div>
    </Modal>
  )
}

function Row({ k, v, muted }: { k: string; v: string; muted?: boolean }) {
  return <div className={`flex justify-between ${muted ? 'text-gray-500 text-xs' : ''}`}><span>{k}</span><span>{v}</span></div>
}

function DiscountDialog({ title, initial, onApply, onClose }: { title: string; initial: Discount | null; onApply: (d: Discount | null) => void; onClose: () => void }) {
  const [kind, setKind] = useState<Discount['kind']>(initial?.kind ?? 'percent')
  const [value, setValue] = useState(initial ? String(initial.kind === 'percent' ? initial.value / 100 : initial.value / 100) : '')
  const apply = () => {
    const n = Number(value.replace(',', '.'))
    if (!value || !Number.isFinite(n) || n <= 0) { onApply(null); return }
    onApply(kind === 'percent' ? { kind, value: Math.round(Math.min(n, 100) * 100) } : { kind, value: Math.round(n * 100) })
  }
  return (
    <Modal title={title} onClose={onClose}>
      <div className="flex gap-2 mb-3">
        {(['percent', 'amount'] as const).map(k => (
          <button key={k} onClick={() => setKind(k)} className={`flex-1 py-2 rounded border dark:border-gray-700 ${kind === k ? 'bg-indigo-600 text-white border-indigo-600' : ''}`}>
            {k === 'percent' ? 'Porcentaje' : 'Monto'}
          </button>
        ))}
      </div>
      {kind === 'percent' && (
        <div className="flex gap-2 mb-2">{[5, 10, 15, 20].map(p => <button key={p} onClick={() => setValue(String(p))} className="flex-1 py-2 rounded border dark:border-gray-700 text-sm">{p}%</button>)}</div>
      )}
      <input autoFocus inputMode="decimal" value={value} onChange={e => setValue(e.target.value)} onKeyDown={e => e.key === 'Enter' && apply()}
             placeholder={kind === 'percent' ? '10' : '$50'} className="w-full bg-gray-50 dark:bg-gray-900 border dark:border-gray-700 rounded px-3 py-2" />
      <div className="flex gap-2 mt-4">
        <button onClick={() => onApply(null)} className="flex-1 border dark:border-gray-700 rounded py-2 text-sm">Quitar</button>
        <button onClick={apply} className="flex-1 bg-indigo-600 text-white rounded py-2 font-semibold">Aplicar</button>
      </div>
    </Modal>
  )
}

function LineDialog({ line, onSave, onRemove, onClose, confirm }: {
  line: CartLine; onSave: (p: Partial<CartLine>) => void; onRemove: () => void; onClose: () => void
  confirm: (o: { message: string; confirmText?: string; danger?: boolean }) => Promise<boolean>
}) {
  const [price, setPrice] = useState(String(line.unit_shelf_cents / 100))
  const [qty, setQty] = useState(line.quantity)
  const [discount, setDiscount] = useState<Discount | null>(line.discount)
  const [discDialog, setDiscDialog] = useState(false)
  const save = async () => {
    const cents = parseMXN(price)
    if (cents === null) return
    const warn = cents !== line.unit_shelf_cents ? priceWarning(line, cents) : null
    if (warn && !(await confirm({ message: `${warn} ¿Continuar?`, confirmText: 'Sí, usar este precio' }))) return
    onSave({ unit_shelf_cents: cents, quantity: qty, discount })
  }
  return (
    <Modal title={line.description} onClose={onClose}>
      <div className="grid grid-cols-2 gap-3">
        <label className="text-xs text-gray-500">Precio unitario (IVA incl.)
          <input autoFocus inputMode="decimal" value={price} onChange={e => setPrice(e.target.value)} onKeyDown={e => e.key === 'Enter' && save()}
                 className="w-full mt-1 bg-gray-50 dark:bg-gray-900 border dark:border-gray-700 rounded px-3 py-2" />
        </label>
        <label className="text-xs text-gray-500">Cantidad {line.max !== null ? `(máx. ${line.max})` : ''}
          <input type="number" min={1} max={line.max ?? undefined} value={qty} onChange={e => setQty(Math.max(1, Number(e.target.value)))}
                 className="w-full mt-1 bg-gray-50 dark:bg-gray-900 border dark:border-gray-700 rounded px-3 py-2" />
        </label>
      </div>
      {line.shelf_cents !== null && <p className="text-xs text-gray-500 mt-2">Precio de anaquel {formatMXN(line.shelf_cents)}{line.cost_cents !== null ? ` · costo ${formatMXN(line.cost_cents)}` : ''}</p>}
      <button onClick={() => setDiscDialog(true)} className="text-sm text-indigo-600 mt-3">
        {discount ? `Descuento: ${discount.kind === 'percent' ? `${discount.value / 100}%` : formatMXN(discount.value)} (cambiar)` : '+ Descuento a esta línea'}
      </button>
      <div className="flex gap-2 mt-4">
        <button onClick={onRemove} className="flex-1 border border-red-300 text-red-600 rounded py-2 text-sm">Quitar del ticket</button>
        <button onClick={save} className="flex-1 bg-indigo-600 text-white rounded py-2 font-semibold">Guardar</button>
      </div>
      {discDialog && <DiscountDialog title="Descuento a la línea" initial={discount} onClose={() => setDiscDialog(false)} onApply={d => { setDiscount(d); setDiscDialog(false) }} />}
    </Modal>
  )
}

function CustomLineDialog({ cats, taxes, onAdd, onClose }: {
  cats: Category[]; taxes: Record<string, number>; onClose: () => void
  onAdd: (description: string, unitCents: number, categoryId: string, rateBp: number, qty: number) => void
}) {
  const [desc, setDesc] = useState('')
  const [price, setPrice] = useState('')
  const [cat, setCat] = useState('accessory')
  const [qty, setQty] = useState(1)
  const category = cats.find(c => c.id === cat)
  const rate = category ? taxes[category.default_tax_category_id] ?? 1600 : 1600
  const submit = () => { const c = parseMXN(price); if (desc.trim() && c !== null && c >= 0) onAdd(desc, c, cat, rate, qty) }
  const field = 'w-full mt-1 bg-gray-50 dark:bg-gray-900 border dark:border-gray-700 rounded px-3 py-2'
  return (
    <Modal title="Artículo libre" onClose={onClose}>
      <label className="text-xs text-gray-500">Descripción<input autoFocus value={desc} onChange={e => setDesc(e.target.value)} className={field} /></label>
      <div className="grid grid-cols-3 gap-3 mt-3">
        <label className="text-xs text-gray-500 col-span-1">Precio<input inputMode="decimal" value={price} onChange={e => setPrice(e.target.value)} onKeyDown={e => e.key === 'Enter' && submit()} className={field} /></label>
        <label className="text-xs text-gray-500">Cantidad<input type="number" min={1} value={qty} onChange={e => setQty(Math.max(1, Number(e.target.value)))} className={field} /></label>
        <label className="text-xs text-gray-500">Categoría
          <select value={cat} onChange={e => setCat(e.target.value)} className={field}>
            {cats.filter(c => c.id !== 'single').map(c => <option key={c.id} value={c.id}>{c.name}</option>)}
          </select>
        </label>
      </div>
      <p className="text-xs text-gray-500 mt-2">No descuenta inventario. IVA {rate / 100}% incluido en el precio.</p>
      <button onClick={submit} className="w-full mt-4 bg-indigo-600 text-white rounded py-3 font-semibold">Agregar</button>
    </Modal>
  )
}

interface Owed { tournament_id: number; name: string; sku_id: number; fee_cents: number; players: { id: number; name: string; customer_id: number | null; status: string }[] }

/** E3 R3: pick the players paying their entry; each becomes one ticket line tied to that player. */
function EntriesDialog({ only, inCart, onClose, onAdd }: {
  only: number | null; inCart: Set<number>; onClose: () => void
  onAdd: (entry: { sku_id: number; tournament: string; fee_cents: number; rate_bp: number }, players: { id: number; name: string }[]) => void
}) {
  const toast = useToast()
  const [list, setList] = useState<Owed[] | null>(null)
  const [sel, setSel] = useState<Set<number>>(new Set())
  useEffect(() => { api.get<Owed[]>('/tournaments/entries/unpaid').then(r => setList(only ? r.data.filter(t => t.tournament_id === only) : r.data)).catch(e => { toast(errorText(e), 'error'); setList([]) }) }, [only, toast])
  const add = async (t: Owed) => {
    try {
      const { data } = await api.get(`/skus/${t.sku_id}`)
      onAdd({ sku_id: t.sku_id, tournament: t.name, fee_cents: t.fee_cents, rate_bp: data.tax.rate_bp }, t.players.filter(p => sel.has(p.id)))
    } catch (e) { toast(errorText(e), 'error') }
  }
  const toggle = (id: number) => setSel(s => { const n = new Set(s); if (n.has(id)) n.delete(id); else n.add(id); return n })
  return (
    <Modal title="Cobrar inscripciones" onClose={onClose}>
      {list === null ? <p className="text-sm text-gray-500">Cargando…</p> : list.length === 0 ? <p className="text-sm text-gray-500">Nadie debe inscripción en los torneos abiertos.</p> : (
        <div className="space-y-4 max-h-[60vh] overflow-y-auto">
          {list.map(t => {
            const mine = t.players.filter(p => sel.has(p.id))
            return (
              <div key={t.tournament_id}>
                <div className="flex items-center gap-2 mb-1"><p className="font-semibold text-sm mr-auto">{t.name} · {formatMXN(t.fee_cents)}</p>
                  <button onClick={() => setSel(s => new Set([...s, ...t.players.filter(p => !inCart.has(p.id)).map(p => p.id)]))} className="text-xs text-indigo-500">Todos</button></div>
                <ul className="space-y-1">{t.players.map(p => (
                  <li key={p.id}><label className={`flex items-center gap-2 text-sm ${inCart.has(p.id) ? 'opacity-50' : ''}`}>
                    <input type="checkbox" disabled={inCart.has(p.id)} checked={sel.has(p.id) || inCart.has(p.id)} onChange={() => toggle(p.id)} />
                    {p.name}{p.customer_id ? <span className="text-xs text-gray-500">cliente</span> : null}{p.status === 'registered' && <span className="text-xs text-amber-500">no ha llegado</span>}{inCart.has(p.id) && <span className="text-xs">ya en el ticket</span>}
                  </label></li>))}</ul>
                {mine.length > 0 && <button onClick={() => add(t)} className="mt-2 bg-indigo-600 text-white px-3 py-1.5 rounded text-sm">Agregar {mine.length} · {formatMXN(mine.length * t.fee_cents)}</button>}
              </div>
            )
          })}
        </div>
      )}
    </Modal>
  )
}

function LudotecaDialog({ onClose, onAdd }: { onClose: () => void; onAdd: (people: number, table: string) => void }) {
  const [people, setPeople] = useState('2')
  const [table, setTable] = useState('')
  const field = 'w-full bg-gray-50 dark:bg-gray-900 border dark:border-gray-700 rounded px-3 py-2 text-sm mt-1'
  return (
    <Modal title="Acceso a la ludoteca" onClose={onClose}>
      <div className="space-y-3">
        <label className="text-xs text-gray-500 block">Personas<input type="number" min={1} max={50} autoFocus value={people} onChange={e => setPeople(e.target.value)} className={field} /></label>
        <label className="text-xs text-gray-500 block">Mesa (opcional)<input value={table} onChange={e => setTable(e.target.value)} placeholder="Mesa 3" className={field} /></label>
        <p className="text-xs text-gray-500">Agrega el acceso por persona y la bebida incluida a $0. La visita se abre al cobrar.</p>
        <button onClick={() => onAdd(Math.max(1, Number(people) || 1), table.trim())} className="w-full bg-indigo-600 hover:bg-indigo-700 text-white rounded py-2 font-semibold">Agregar al ticket</button>
      </div>
    </Modal>
  )
}
