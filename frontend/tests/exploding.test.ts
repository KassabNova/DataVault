// Pixel font and layout behind <ExplodingText> (the logo).
import { test } from 'node:test'
import assert from 'node:assert/strict'
import { FONT, glyphFor, layoutText, registerGlyph } from '../src/components/exploding/font.ts'

test('every glyph is 5 rows of equal width; A–Z and 0–9 covered', () => {
  for (const [c, rows] of Object.entries(FONT)) {
    assert.equal(rows.length, 5, c)
    assert.ok(rows.every(r => r.length === rows[0].length && /^[#.]+$/.test(r)), c)
  }
  for (const c of 'ABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789') assert.ok(FONT[c], c)
})

test('K, A, S, B match the original KassabNova page', () => {
  assert.deepEqual(FONT.K, ['#..#', '#.#.', '##..', '#.#.', '#..#'])
  assert.deepEqual(FONT.A, ['.##.', '#..#', '####', '#..#', '#..#'])
  assert.deepEqual(FONT.S, ['.###', '#...', '.##.', '...#', '###.'])
  assert.deepEqual(FONT.B, ['###.', '#..#', '###.', '#..#', '###.'])
})

test('lowercase and accents use the plain capital', () => {
  assert.equal(glyphFor('a'), FONT.A)
  assert.equal(glyphFor('Ñ'), FONT.N)
})

test('layout: 4 squares per pixel, spaces, new lines, unknown characters', () => {
  const { letters, width, height } = layoutText('KA')
  assert.equal(letters[0].squares.length, 40)
  assert.equal(letters[1].x, 22)
  assert.equal(width, 42)
  assert.equal(height, 25)
  const two = layoutText('A B\nC')
  assert.ok(two.letters[1].space)
  assert.equal(two.letters[3].x, 0)
  assert.equal(two.height, 56)
  assert.equal(layoutText('€').letters[0].squares.length, layoutText('?').letters[0].squares.length)
  registerGlyph('€', ['.###', '#...', '###.', '#...', '.###'])
  assert.notEqual(layoutText('€').letters[0].squares.length, layoutText('?').letters[0].squares.length)
  assert.throws(() => registerGlyph('x', ['##', '#']))
})
