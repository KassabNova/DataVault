// POS cart model: totals, discounts, stock limits, payload, payments.
import { test } from 'node:test'
import assert from 'node:assert/strict'
import { addCustom, addEntry, addSku, balance, CartError, EMPTY_CART, loadCart, priceWarning, removeLine, salePayload, totalBeforePoints, totals, updateLine } from '../src/pages/pos/cart.ts'

const coke = { id: 1, name: 'Coca', category_id: 'drink', tax: { rate_bp: 1600 }, shelf_price_cents: 2500, cost_cents: 1200, sellable: 3, tracked: true }
const box = { id: 2, name: 'Box', category_id: 'sealed', tax: { rate_bp: 1600 }, shelf_price_cents: 220000, cost_cents: 150000, sellable: 2, tracked: true }
const sleeve = { id: 3, name: 'Enfundado', category_id: 'service', tax: { rate_bp: 1600 }, shelf_price_cents: 1000, sellable: null, tracked: false }

test('adding merges lines and enforces sellable stock', () => {
  let c = addSku(addSku(EMPTY_CART, coke), coke)
  assert.equal(c.lines.length, 1); assert.equal(c.lines[0].quantity, 2)
  c = addSku(c, coke)
  assert.throws(() => addSku(c, coke), CartError)
  assert.throws(() => updateLine(c, 'sku-1', { quantity: 4 }), CartError)
  c = addSku(c, sleeve, 50)   // untracked: no limit
  assert.equal(c.lines[1].quantity, 50)
})

test('same totals as the server: mixed ticket with discounts', () => {
  // same ticket as backend test_mixed_ticket_split_payment
  let c = addSku(addSku(addSku(EMPTY_CART, box), coke, 2), sleeve)
  c = addCustom(c, 'Dados sueltos', 3000, 'accessory', 1600)
  c = { ...c, ticketDiscount: { kind: 'amount', value: 1000 } }
  const t = totals(c)
  assert.equal(t.total_cents, 228000); assert.equal(t.discount_cents, 1000); assert.equal(t.net_cents + t.tax_cents, t.total_cents)
})

test('percent discounts match the backend test', () => {
  let c = addSku(EMPTY_CART, { ...coke, sellable: 10 }, 4)
  c = updateLine(c, 'sku-1', { unit_shelf_cents: 2000, discount: { kind: 'percent', value: 1000 } })
  c = { ...c, ticketDiscount: { kind: 'percent', value: 500 } }
  const t = totals(c)
  assert.equal(t.total_cents, 6840); assert.equal(t.discount_cents, 800 + 360)
  const p = salePayload(c, [{ method: 'cash', amount_cents: 6840, tendered_cents: 7000 }])
  assert.deepEqual(p.lines[0], { sku_id: 1, quantity: 4, unit_shelf_cents: 2000, line_discount_cents: 800 })
  assert.equal(p.ticket_discount_cents, 360); assert.equal(p.expected_total_cents, 6840)
  assert.equal(p.payments[0].tendered_cents, 7000)
})

test('price warnings below cost and 30 % under shelf', () => {
  const l = addSku(EMPTY_CART, box).lines[0]
  assert.match(priceWarning(l, 140000)!, /costo/)
  assert.match(priceWarning(l, 150000)!, /30 %/)
  assert.equal(priceWarning(l, 200000), null)
})

test('split payments: remaining and change', () => {
  assert.deepEqual(balance(10000, [{ method: 'card', amount_cents: 6000 }, { method: 'cash', amount_cents: 4000, tendered_cents: 5000 }]),
    { paid: 10000, remaining: 0, change: 1000 })
})

test('cart survives reload; bad storage gives an empty cart', () => {
  const c = removeLine(addSku(addSku(EMPTY_CART, coke), box), 'sku-2')
  assert.deepEqual(loadCart(JSON.stringify(c)), JSON.parse(JSON.stringify(c)))
  assert.deepEqual(loadCart('{oops'), EMPTY_CART)
})

test('points redemption is a ticket discount and goes in the payload', () => {
  let c = addSku(addSku(EMPTY_CART, box), coke)
  c = { ...c, customer: { id: 9, name: 'M', code: 'ABCDE', credit_cents: 100000, points_cents: 10000 }, pointsRedeem: 10000 }
  assert.equal(totalBeforePoints(c), 222500)
  assert.equal(totals(c).total_cents, 212500)
  const p = salePayload(c, [{ method: 'store_credit', amount_cents: 100000 }, { method: 'cash', amount_cents: 112500 }])
  assert.equal(p.ticket_discount_cents, 0)
  assert.equal(p.points_redeem_cents, 10000)
  assert.equal(p.customer_id, 9)
  assert.deepEqual(loadCart(JSON.stringify({ lines: [], ticketDiscount: null })), EMPTY_CART)
})

test('tournament entries: one line per player, carried to the sale payload', () => {
  const e = { sku_id: 9, tournament: 'Riftbound', fee_cents: 10000, rate_bp: 1600 }
  let c = addEntry(EMPTY_CART, e, { id: 1, name: 'Ana' })
  c = addEntry(c, e, { id: 2, name: 'Beto' })
  c = addEntry(c, e, { id: 1, name: 'Ana' })   // same player twice: ignored
  assert.equal(c.lines.length, 2)
  const p = salePayload(c, [{ method: 'card', amount_cents: 20000 }])
  assert.deepEqual(p.lines.map((l: { tournament_player_id?: number }) => l.tournament_player_id), [1, 2])
  assert.equal(p.expected_total_cents, 20000)
})
