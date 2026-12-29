// Code 128 encoder used for shelf labels.
import { test } from 'node:test'
import assert from 'node:assert/strict'
import { code128Values, code128Widths } from '../src/services/barcode.ts'

test('known checksum: "S000123" in set B', () => {
  const v = code128Values('S000123')
  // start B, S=51, 0=16 ×3, 1=17, 2=18, 3=19
  assert.deepEqual(v.slice(0, 8), [104, 51, 16, 16, 16, 17, 18, 19])
  const sum = 104 + 51 * 1 + 16 * 2 + 16 * 3 + 16 * 4 + 17 * 5 + 18 * 6 + 19 * 7
  assert.equal(v[8], sum % 103)
  assert.equal(v[9], 106)
})

test('every symbol is 11 modules, stop is 13', () => {
  const w = code128Widths('ABC')
  assert.equal(w.reduce((a, b) => a + b, 0), 11 * 5 + 13)
})

test('rejects non-printable characters', () => {
  assert.throws(() => code128Values('ñ'))
  assert.throws(() => code128Values(''))
})
