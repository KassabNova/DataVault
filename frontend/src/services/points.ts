/**
 * Points arithmetic, TypeScript twin of backend/app/loyalty/points.py.
 * Integer cents; 1 point = 100 cents. Tested against
 * backend/tests/fixtures/points_vectors.json so the POS shows exactly what the
 * server will award.
 */
import { percentOf, spread } from './tax.ts'

export class PointsError extends Error {}

export interface Earned { lines: number[]; cashBonus: number; total: number }

export function earn(lineTotals: number[], ratesBp: number[], creditPaid: number, cashKept: number,
  cashBonusBp: number, capCents: number): Earned {
  if (lineTotals.length !== ratesBp.length) throw new PointsError('one rate per line')
  const ticket = lineTotals.reduce((a, b) => a + b, 0)
  if (creditPaid < 0 || cashKept < 0 || creditPaid > ticket) throw new PointsError("payments don't fit the ticket")
  const shares = ticket ? spread(creditPaid, lineTotals) : lineTotals.map(() => 0)
  const lines = lineTotals.map((t, i) => percentOf(t - shares[i], ratesBp[i]))
  const cashBonus = percentOf(Math.min(cashKept, ticket - creditPaid), cashBonusBp)
  return { lines, cashBonus, total: Math.min(lines.reduce((a, b) => a + b, 0) + cashBonus, capCents) }
}

export function maxRedeem(ticketTotal: number, balance: number, stepPoints: number, maxPct: number): number {
  const step = stepPoints * 100
  if (step <= 0) throw new PointsError('step must be positive')
  const limit = Math.min(Math.floor((ticketTotal * maxPct) / 100), Math.max(balance, 0))
  return limit - (limit % step)
}

export function reverseFraction(earned: number, returned: number, lineTotal: number): number {
  if (lineTotal <= 0) return 0
  return Math.min(earned, Math.floor((2 * earned * returned + lineTotal) / (2 * lineTotal)))
}

/** Whole points shown to people, rounded toward zero. */
export const displayPoints = (cents: number) => Math.trunc(cents / 100)
