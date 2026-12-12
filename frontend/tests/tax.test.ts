// Runs with: node --experimental-strip-types --test tests/   (Node 22.6+)
// Checks the TypeScript tax functions against the same vectors as the backend.
import { test } from 'node:test'
import assert from 'node:assert/strict'
import { readFileSync } from 'node:fs'
import { computeTicket, roundPrice, shelfFromNet, splitTax, spread, TaxError } from '../src/services/tax.ts'

const V = JSON.parse(readFileSync(new URL('../../backend/tests/fixtures/tax_vectors.json', import.meta.url), 'utf8'))

test('shelf from net', () => {
  for (const v of V.shelf_from_net) assert.equal(shelfFromNet(v.net, v.rate_bp), v.shelf, JSON.stringify(v))
})

test('split tax', () => {
  for (const v of V.split_tax) assert.deepEqual(splitTax(v.total, v.rate_bp), [v.net, v.tax], JSON.stringify(v))
})

test('spread', () => {
  for (const v of V.spread) assert.deepEqual(spread(v.amount, v.weights), v.shares, JSON.stringify(v))
})

test('tickets match the backend exactly', () => {
  for (const v of V.tickets) assert.deepEqual(computeTicket(v.lines, v.ticket_discount_cents), v.expected, v.name)
})

test('invalid tickets are rejected', () => {
  for (const v of V.errors) assert.throws(() => computeTicket(v.lines, v.ticket_discount_cents), TaxError)
})

test('rounding rules', () => {
  assert.equal(roundPrice(34995, 'up_5'), 35000)
  assert.equal(roundPrice(34750, 'nearest_5'), 35000)
  assert.equal(roundPrice(34749, 'nearest_5'), 34500)
  assert.equal(roundPrice(1234, 'none'), 1234)
})

test('random tickets add up', () => {
  let seed = 1
  const rnd = (n: number) => { seed = (seed * 1103515245 + 12345) % 2 ** 31; return seed % (n + 1) }
  for (let k = 0; k < 2000; k++) {
    const lines = Array.from({ length: 1 + rnd(5) }, () => {
      const unit = 1 + rnd(500000), qty = 1 + rnd(4)
      return { unit_shelf_cents: unit, quantity: qty, rate_bp: [0, 800, 1600][rnd(2)], line_discount_cents: rnd(Math.floor(unit * qty / 3)) }
    })
    const after = lines.reduce((a, l) => a + l.unit_shelf_cents * l.quantity - l.line_discount_cents, 0)
    const disc = rnd(after)
    const r = computeTicket(lines, disc)
    assert.equal(r.total_cents, after - disc)
    assert.equal(r.net_cents + r.tax_cents, r.total_cents)
  }
})
