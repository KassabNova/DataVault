// Pixel font and layout for <ExplodingText>. No React here, so it runs under
// `node --test` and could drive another renderer.
//
// Each glyph is 5 rows of '#' (pixel on) and '.' (off), 3–5 columns wide.
// Every pixel is drawn as 2×2 small squares, as on the original KassabNova
// page, so an explosion throws 4 pieces per pixel.

export type Glyph = readonly string[]

/** The original KassabNova palette. */
export const DEFAULT_COLORS = ['#ff6f35', '#ffb22d', '#f7df00', '#26ff6c', '#268bff', '#8b3cff']

export const FONT: Record<string, Glyph> = {
  A: ['.##.', '#..#', '####', '#..#', '#..#'],
  B: ['###.', '#..#', '###.', '#..#', '###.'],
  C: ['.###', '#...', '#...', '#...', '.###'],
  D: ['###.', '#..#', '#..#', '#..#', '###.'],
  E: ['####', '#...', '###.', '#...', '####'],
  F: ['####', '#...', '###.', '#...', '#...'],
  G: ['.###', '#...', '#.##', '#..#', '.###'],
  H: ['#..#', '#..#', '####', '#..#', '#..#'],
  I: ['###', '.#.', '.#.', '.#.', '###'],
  J: ['..##', '...#', '...#', '#..#', '.##.'],
  K: ['#..#', '#.#.', '##..', '#.#.', '#..#'],
  L: ['#...', '#...', '#...', '#...', '####'],
  M: ['#...#', '##.##', '#.#.#', '#...#', '#...#'],
  N: ['#..#', '##.#', '#.##', '#..#', '#..#'],
  O: ['.##.', '#..#', '#..#', '#..#', '.##.'],
  P: ['###.', '#..#', '###.', '#...', '#...'],
  Q: ['.##.', '#..#', '#..#', '#.#.', '.#.#'],
  R: ['###.', '#..#', '###.', '#.#.', '#..#'],
  S: ['.###', '#...', '.##.', '...#', '###.'],
  T: ['###', '.#.', '.#.', '.#.', '.#.'],
  U: ['#..#', '#..#', '#..#', '#..#', '.##.'],
  V: ['#...#', '#...#', '.#.#.', '.#.#.', '..#..'],
  W: ['#...#', '#...#', '#.#.#', '##.##', '#...#'],
  X: ['#...#', '.#.#.', '..#..', '.#.#.', '#...#'],
  Y: ['#.#', '#.#', '.#.', '.#.', '.#.'],
  Z: ['####', '...#', '.##.', '#...', '####'],
  0: ['.##.', '#.##', '##.#', '#..#', '.##.'],
  1: ['.#.', '##.', '.#.', '.#.', '###'],
  2: ['###.', '...#', '.##.', '#...', '####'],
  3: ['###.', '...#', '.##.', '...#', '###.'],
  4: ['#..#', '#..#', '####', '...#', '...#'],
  5: ['####', '#...', '###.', '...#', '###.'],
  6: ['.##.', '#...', '###.', '#..#', '.##.'],
  7: ['####', '...#', '..#.', '.#..', '.#..'],
  8: ['.##.', '#..#', '.##.', '#..#', '.##.'],
  9: ['.##.', '#..#', '.###', '...#', '.##.'],
  ' ': ['..', '..', '..', '..', '..'],
  '.': ['.', '.', '.', '.', '#'],
  ',': ['..', '..', '..', '.#', '#.'],
  '!': ['#', '#', '#', '.', '#'],
  '?': ['###.', '...#', '.##.', '....', '.#..'],
  ':': ['.', '#', '.', '#', '.'],
  "'": ['#', '#', '.', '.', '.'],
  '-': ['...', '...', '###', '...', '...'],
  '+': ['...', '.#.', '###', '.#.', '...'],
  '/': ['...#', '..#.', '.##.', '.#..', '#...'],
  '#': ['.#.#.', '#####', '.#.#.', '#####', '.#.#.'],
  '&': ['.##.', '#..#', '.##.', '#.#.', '.#.#'],
  '♥': ['.#.#.', '#####', '#####', '.###.', '..#..'],
}

/** Add or replace a glyph, e.g. registerGlyph('Ñ', [...]) or a logo symbol. */
export function registerGlyph(char: string, rows: Glyph): void {
  const width = rows[0]?.length ?? 0
  if (rows.length !== 5 || !width || !rows.every(r => r.length === width && /^[#.]+$/.test(r))) {
    throw new Error(`glyph "${char}": needs 5 rows of the same width using only '#' and '.'`)
  }
  FONT[char] = rows
}

/** Exact glyph, else the capital, else the capital without accents (Ñ → N). */
export function glyphFor(char: string): Glyph | null {
  if (FONT[char]) return FONT[char]
  const upper = char.toUpperCase()
  if (FONT[upper]) return FONT[upper]
  return FONT[upper.normalize('NFD').replace(/[\u0300-\u036f]/g, '')] ?? null
}

export const PITCH = 5    // font units per pixel; a 4-column letter is 20 wide
export const SUB = 1.7    // offset of the 2×2 squares inside a pixel
export const SQUARE = 1.8 // side of one square

export interface Square { x: number; y: number }
export interface LetterLayout {
  char: string
  line: number
  x: number
  y: number
  width: number
  height: number
  squares: Square[]
  space: boolean
}
export interface TextLayout { letters: LetterLayout[]; width: number; height: number }

export function layoutText(text: string, { letterGap = 2, lineGap = 6, unknown = '?' } = {}): TextLayout {
  const letters: LetterLayout[] = []
  const lines = text.split('\n')
  let width = 0
  lines.forEach((line, lineIndex) => {
    let x = 0
    const y = lineIndex * (5 * PITCH + lineGap)
    for (const char of line) {
      const rows = glyphFor(char) ?? glyphFor(unknown) ?? FONT['?']
      const squares: Square[] = []
      rows.forEach((row, r) => [...row].forEach((cell, c) => {
        if (cell !== '#') return
        const px = x + c * PITCH, py = y + r * PITCH
        squares.push({ x: px, y: py }, { x: px + SUB, y: py }, { x: px, y: py + SUB }, { x: px + SUB, y: py + SUB })
      }))
      const w = rows[0].length * PITCH
      letters.push({ char, line: lineIndex, x, y, width: w, height: 5 * PITCH, squares, space: squares.length === 0 })
      x += w + letterGap
    }
    width = Math.max(width, x - letterGap)
  })
  return { letters, width: Math.max(width, 0), height: lines.length * 5 * PITCH + (lines.length - 1) * lineGap }
}
