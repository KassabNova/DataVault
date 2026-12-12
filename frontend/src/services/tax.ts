/**
 * POS tax and price arithmetic, TypeScript twin of backend/app/pos/tax.py.
 * Integer cents only. Both are tested against
 * backend/tests/fixtures/tax_vectors.json, so the cart total shown in the
 * POS is exactly what the server will accept.
 *
 * Rules: shelf price is tax-included; line tax is worked back from the line
 * total (net = round(total / (1 + rate)), tax = total − net); a ticket
 * discount is spread by largest remainder over line totals after line
 * discounts.
 */

export const BP = 10_000

export class TaxError extends Error {}

function divHalfUp(numerator: number, denominator: number): number {
  if (numerator < 0 || denominator <= 0) throw new TaxError('amounts must be non-negative')
  if (!Number.isSafeInteger(numerator)) throw new TaxError('amount too large')
  return Math.floor((2 * numerator + denominator) / (2 * denominator))
}

export function shelfFromNet(netCents: number, rateBp: number): number {
  return divHalfUp(netCents * (BP + rateBp), BP)
}

export function splitTax(totalCents: number, rateBp: number): [number, number] {
  const net = divHalfUp(totalCents * BP, BP + rateBp)
  return [net, totalCents - net]
}

export function percentOf(amountCents: number, percentBp: number): number {
  return divHalfUp(amountCents * percentBp, BP)
}

export function spread(amountCents: number, weights: number[]): number[] {
  if (amountCents < 0 || weights.some(w => w < 0)) throw new TaxError('amounts must be non-negative')
  const total = weights.reduce((a, b) => a + b, 0)
  if (amountCents === 0) return weights.map(() => 0)
  if (total === 0) throw new TaxError('nothing to spread the amount over')
  const shares = weights.map(w => Math.floor((amountCents * w) / total))
  const remainders = weights.map(w => (amountCents * w) % total)
  let left = amountCents - shares.reduce((a, b) => a + b, 0)
  const order = weights.map((_, i) => i).sort((a, b) => remainders[b] - remainders[a] || a - b)
  for (const i of order) {
    if (left <= 0) break
    shares[i] += 1
    left -= 1
  }
  return shares
}

export interface LineInput { unit_shelf_cents: number; quantity: number; rate_bp: number; line_discount_cents?: number }
export interface LineResult {
  gross_cents: number; line_discount_cents: number; ticket_discount_cents: number
  total_cents: number; net_cents: number; tax_cents: number; rate_bp: number
}
export interface TicketResult {
  lines: LineResult[]; subtotal_cents: number; discount_cents: number
  net_cents: number; tax_cents: number; total_cents: number
  tax_by_rate: Record<string, { net: number; tax: number; total: number }>
}

export function computeTicket(lines: LineInput[], ticketDiscountCents = 0): TicketResult {
  const afterLine = lines.map(l => {
    const disc = l.line_discount_cents ?? 0
    if (l.quantity <= 0) throw new TaxError('quantity must be positive')
    if (l.unit_shelf_cents < 0 || l.rate_bp < 0 || disc < 0) throw new TaxError('amounts must be non-negative')
    const gross = l.unit_shelf_cents * l.quantity
    if (disc > gross) throw new TaxError('line discount larger than the line')
    return gross - disc
  })
  if (ticketDiscountCents > afterLine.reduce((a, b) => a + b, 0)) throw new TaxError('ticket discount larger than the ticket')
  const shares = spread(ticketDiscountCents, afterLine)
  const byRate: Record<string, { net: number; tax: number; total: number }> = {}
  const out: LineResult[] = lines.map((l, i) => {
    const total = afterLine[i] - shares[i]
    const [net, tax] = splitTax(total, l.rate_bp)
    const b = (byRate[String(l.rate_bp)] ??= { net: 0, tax: 0, total: 0 })
    b.net += net; b.tax += tax; b.total += total
    return {
      gross_cents: l.unit_shelf_cents * l.quantity, line_discount_cents: l.line_discount_cents ?? 0,
      ticket_discount_cents: shares[i], total_cents: total, net_cents: net, tax_cents: tax, rate_bp: l.rate_bp,
    }
  })
  const sum = (f: (r: LineResult) => number) => out.reduce((a, r) => a + f(r), 0)
  const sortedRates = Object.fromEntries(Object.keys(byRate).sort((a, b) => Number(a) - Number(b)).map(k => [k, byRate[k]]))
  return {
    lines: out, subtotal_cents: sum(r => r.gross_cents),
    discount_cents: sum(r => r.line_discount_cents + r.ticket_discount_cents),
    net_cents: sum(r => r.net_cents), tax_cents: sum(r => r.tax_cents), total_cents: sum(r => r.total_cents),
    tax_by_rate: sortedRates,
  }
}

const ROUNDING_STEPS: Record<string, number> = { none: 0, up_1: 100, up_5: 500, up_10: 1000, nearest_5: 500, nearest_10: 1000 }

export function roundPrice(cents: number, rule: string): number {
  const step = ROUNDING_STEPS[rule]
  if (step === undefined) throw new TaxError(`unknown rounding rule ${rule}`)
  if (step === 0) return cents
  if (rule.startsWith('up_')) return Math.ceil(cents / step) * step
  return divHalfUp(cents, step) * step
}
