// POS cart model (E1 task 8). Pure functions so they run under node:test.
// Integer cents only; totals come from the shared tax function so the POS
// shows exactly what the server will accept.
import { computeTicket, percentOf, type TicketResult } from '../../services/tax.ts'

export type Discount = { kind: 'amount' | 'percent'; value: number }  // amount in cents, percent in basis points

export interface CartLine {
  key: string
  sku_id: number | null          // null = custom line (untracked)
  description: string
  category_id: string
  rate_bp: number
  unit_shelf_cents: number       // may be changed by staff
  shelf_cents: number | null     // the SKU's own shelf price, for the "30 % below" check
  cost_cents: number | null
  quantity: number
  max: number | null             // sellable units for tracked SKUs
  discount: Discount | null
  meta?: { condition?: string | null; language?: string | null; finish?: string | null; image?: string | null; code?: string | null; locations?: Loc[] }
  location_id?: number | null    // singles: stack or binder the card comes from (E5)
  tournament_player_id?: number | null  // E3: entry fee for this player (one line per player)
}

/** Customer on the ticket (E2): balances as they were when selected. */
export interface CartCustomer { id: number; name: string; code: string | null; credit_cents: number; points_cents: number }

export interface Cart {
  lines: CartLine[]; ticketDiscount: Discount | null
  customer?: CartCustomer | null
  pointsRedeem?: number          // cents (1 point = 100), a ticket discount on top of the staff discount
}

export const EMPTY_CART: Cart = { lines: [], ticketDiscount: null, customer: null, pointsRedeem: 0 }
export const STORAGE_KEY = 's7_pos_cart'

export interface Loc { location_id: number; code: string; label: string | null; qty: number }

export interface SkuLike {
  id: number; name: string; code?: string | null; category_id: string; tax: { rate_bp: number }
  shelf_price_cents: number | null; cost_cents?: number | null; sellable: number | null; tracked: boolean
  condition?: string | null; language?: string | null; finish?: string | null; image_url?: string | null; locations?: Loc[]
}

export class CartError extends Error {}

export function lineDiscountCents(l: CartLine): number {
  if (!l.discount) return 0
  const gross = l.unit_shelf_cents * l.quantity
  const cents = l.discount.kind === 'percent' ? percentOf(gross, l.discount.value) : l.discount.value
  return Math.min(cents, gross)
}

export function ticketDiscountCents(cart: Cart): number {
  if (!cart.ticketDiscount) return 0
  const afterLine = cart.lines.reduce((s, l) => s + l.unit_shelf_cents * l.quantity - lineDiscountCents(l), 0)
  const d = cart.ticketDiscount
  return Math.min(d.kind === 'percent' ? percentOf(afterLine, d.value) : d.value, afterLine)
}

const ticketLines = (cart: Cart) => cart.lines.map(l => ({
  unit_shelf_cents: l.unit_shelf_cents, quantity: l.quantity, rate_bp: l.rate_bp, line_discount_cents: lineDiscountCents(l),
}))

/** Ticket with every discount, points included: what the customer pays. */
export function totals(cart: Cart): TicketResult {
  return computeTicket(ticketLines(cart), ticketDiscountCents(cart) + (cart.pointsRedeem ?? 0))
}

/** Total before points: the base for the redemption limit (server does the same). */
export function totalBeforePoints(cart: Cart): number {
  return computeTicket(ticketLines(cart), ticketDiscountCents(cart)).total_cents
}

/** Add a SKU (or one more of it). Throws when it would sell more than is sellable. */
export function addSku(cart: Cart, sku: SkuLike, qty = 1): Cart {
  if (sku.shelf_price_cents === null) throw new CartError(`${sku.name} no tiene precio`)
  const max = sku.tracked ? sku.sellable ?? 0 : null
  const existing = cart.lines.find(l => l.sku_id === sku.id)
  const want = (existing?.quantity ?? 0) + qty
  if (max !== null && want > max) throw new CartError(max === 0 ? `${sku.name}: sin existencias` : `${sku.name}: solo hay ${max}`)
  if (existing) return { ...cart, lines: cart.lines.map(l => (l === existing ? { ...l, quantity: want, max } : l)) }
  const line: CartLine = {
    key: `sku-${sku.id}`, sku_id: sku.id, description: sku.name, category_id: sku.category_id, rate_bp: sku.tax.rate_bp,
    unit_shelf_cents: sku.shelf_price_cents, shelf_cents: sku.shelf_price_cents, cost_cents: sku.cost_cents ?? null,
    quantity: qty, max, discount: null,
    meta: { condition: sku.condition, language: sku.language, finish: sku.finish, image: sku.image_url, code: sku.code, locations: sku.locations },
  }
  return { ...cart, lines: [...cart.lines, line] }
}

/** Tournament entry (E3): one line per player, never merged, quantity fixed at 1. */
export function addEntry(cart: Cart, entry: { sku_id: number; tournament: string; fee_cents: number; rate_bp: number }, player: { id: number; name: string }): Cart {
  if (cart.lines.some(l => l.tournament_player_id === player.id)) return cart
  const line: CartLine = {
    key: `entry-${player.id}`, sku_id: entry.sku_id, description: `${player.name} · Inscripción ${entry.tournament}`, category_id: 'event',
    rate_bp: entry.rate_bp, unit_shelf_cents: entry.fee_cents, shelf_cents: entry.fee_cents, cost_cents: null, quantity: 1, max: 1,
    discount: null, tournament_player_id: player.id,
  }
  return { ...cart, lines: [...cart.lines, line] }
}

export function addCustom(cart: Cart, description: string, unitCents: number, categoryId: string, rateBp: number, qty = 1): Cart {
  if (!description.trim() || unitCents < 0 || qty < 1) throw new CartError('describe el artículo y su precio')
  const line: CartLine = {
    key: `custom-${Date.now()}-${cart.lines.length}`, sku_id: null, description: description.trim(), category_id: categoryId,
    rate_bp: rateBp, unit_shelf_cents: unitCents, shelf_cents: null, cost_cents: null, quantity: qty, max: null, discount: null,
  }
  return { ...cart, lines: [...cart.lines, line] }
}

export function updateLine(cart: Cart, key: string, patch: Partial<Pick<CartLine, 'quantity' | 'unit_shelf_cents' | 'discount'>>): Cart {
  return {
    ...cart,
    lines: cart.lines.map(l => {
      if (l.key !== key) return l
      const next = { ...l, ...patch }
      if (next.quantity < 1) next.quantity = 1
      if (next.max !== null && next.quantity > next.max) throw new CartError(`solo hay ${next.max}`)
      if (next.unit_shelf_cents < 0) throw new CartError('el precio no puede ser negativo')
      return next
    }),
  }
}

export const removeLine = (cart: Cart, key: string): Cart => ({ ...cart, lines: cart.lines.filter(l => l.key !== key) })

/** A price that needs confirmation (E1 R5.3): below cost, or more than 30 % below the shelf price. */
export function priceWarning(l: CartLine, unitCents: number): string | null {
  if (l.cost_cents !== null && unitCents < l.cost_cents) return 'Este precio está por debajo del costo.'
  if (l.shelf_cents !== null && unitCents < l.shelf_cents * 0.7) return 'Este precio es más de 30 % menor que el de anaquel.'
  return null
}

export interface PaymentDraft { method: 'cash' | 'card' | 'transfer' | 'store_credit'; amount_cents: number; tendered_cents?: number | null; reference?: string }

/** Payload for POST /sales. Discounts are sent as cents so server and POS agree to the cent. */
export function salePayload(cart: Cart, payments: PaymentDraft[], notes?: string) {
  const t = totals(cart)
  return {
    lines: cart.lines.map(l => ({
      ...(l.sku_id !== null ? { sku_id: l.sku_id } : { description: l.description, category_id: l.category_id }),
      quantity: l.quantity, unit_shelf_cents: l.unit_shelf_cents, line_discount_cents: lineDiscountCents(l),
      ...(l.location_id ? { location_id: l.location_id } : {}),
      ...(l.tournament_player_id ? { tournament_player_id: l.tournament_player_id } : {}),
    })),
    ticket_discount_cents: ticketDiscountCents(cart),
    expected_total_cents: t.total_cents,
    ...(cart.customer ? { customer_id: cart.customer.id } : {}),
    ...(cart.pointsRedeem ? { points_redeem_cents: cart.pointsRedeem } : {}),
    payments: payments.filter(p => p.amount_cents > 0).map(p => ({
      method: p.method, amount_cents: p.amount_cents,
      ...(p.method === 'cash' && p.tendered_cents ? { tendered_cents: p.tendered_cents } : {}),
      ...(p.reference ? { reference: p.reference } : {}),
    })),
    ...(notes ? { notes } : {}),
  }
}

/** Remaining to pay and change for cash. */
export function balance(totalCents: number, payments: PaymentDraft[]) {
  const paid = payments.reduce((s, p) => s + p.amount_cents, 0)
  const change = payments.reduce((s, p) => s + (p.method === 'cash' && p.tendered_cents ? Math.max(0, p.tendered_cents - p.amount_cents) : 0), 0)
  return { paid, remaining: totalCents - paid, change }
}

export function loadCart(raw: string | null): Cart {
  try {
    const c = raw ? JSON.parse(raw) : null
    return c && Array.isArray(c.lines)
      ? { lines: c.lines, ticketDiscount: c.ticketDiscount ?? null, customer: c.customer ?? null, pointsRedeem: c.pointsRedeem ?? 0 }
      : EMPTY_CART
  } catch {
    return EMPTY_CART
  }
}
