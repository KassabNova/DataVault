import { test } from 'node:test'
import assert from 'node:assert/strict'
import { readFileSync } from 'node:fs'
import { earn, maxRedeem, reverseFraction, displayPoints } from '../src/services/points.ts'

const V = JSON.parse(readFileSync(new URL('../../backend/tests/fixtures/points_vectors.json', import.meta.url), 'utf8'))

test('earn vectors', () => {
  for (const v of V.earn) {
    const e = earn(v.line_totals, v.rates_bp, v.credit_paid, v.cash_kept, v.cash_bonus_bp, v.cap_cents)
    assert.deepEqual([e.lines, e.cashBonus, e.total], [v.lines, v.cash_bonus, v.total], v.name)
  }
})

test('redeem limits and reversals', () => {
  for (const v of V.max_redeem) assert.equal(maxRedeem(v.ticket_total, v.balance, v.step_points, v.max_pct), v.result)
  for (const v of V.reverse_fraction) assert.equal(reverseFraction(v.earned, v.returned, v.line_total), v.result)
  assert.equal(displayPoints(4538), 45)
})
