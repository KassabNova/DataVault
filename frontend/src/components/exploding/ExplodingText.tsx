import { useCallback, useEffect, useImperativeHandle, useLayoutEffect, useMemo, useRef, useState, type CSSProperties, type Ref } from 'react'
import ExplodingLetter, { type Burst } from './ExplodingLetter.tsx'
import { DEFAULT_COLORS, SQUARE, layoutText, type TextLayout } from './font.ts'

export type ExplodeTrigger = 'hover' | 'word' | 'click' | 'visible' | 'none'

export interface ExplodingTextOptions {
  /** 'hover' per letter (default), 'word' = hover anywhere explodes all, 'click' toggles a letter,
   *  'visible' pulses when scrolled into view, 'none' = only through the ref. */
  trigger?: ExplodeTrigger
  /** One colour per visible letter, cycling. */
  colors?: string[]
  /** 'letter' (default): pieces take their letter's colour; 'pixel': random palette colour per piece. */
  colorMode?: 'letter' | 'pixel'
  /** Resting colour. Default 'currentColor', so Tailwind text-* classes colour the logo. */
  color?: string
  /** How far pieces fly, in font units (a letter is about 20 wide). */
  spread?: number
  /** Max random rotation of a piece in degrees. */
  rotate?: number
  duration?: number
  easing?: string
  /** ms between letters when the whole text explodes or pulses. */
  stagger?: number
  /** ms a pulse stays exploded before reassembling. */
  pulseHold?: number
  /** Pulse once when first shown, like the original intro. */
  pulseOnMount?: boolean
  letterGap?: number
  lineGap?: number
}

export interface ExplodingTextHandle {
  /** With no index: every letter. */
  explode(index?: number): void
  implode(index?: number): void
  toggle(index?: number): void
  pulse(index?: number, hold?: number): void
}

export interface ExplodingTextProps extends ExplodingTextOptions {
  /** Any text; '\n' starts a new line. Lowercase uses capitals, accents are dropped. */
  text: string
  className?: string
  style?: CSSProperties
  /** Defaults to the text. */
  label?: string
  onExplode?: (index: number, char: string) => void
  onImplode?: (index: number, char: string) => void
  ref?: Ref<ExplodingTextHandle>
}

const rand = (min: number, max: number) => Math.random() * (max - min) + min
const prefersReducedMotion = () =>
  typeof window !== 'undefined' && window.matchMedia?.('(prefers-reduced-motion: reduce)').matches

/**
 * Text drawn in a pixel font whose squares fly apart in colour and snap back.
 *
 *   <ExplodingText text="Riftbound" />
 *   const ref = useRef<ExplodingTextHandle>(null); ref.current?.pulse()
 */
export default function ExplodingText({
  text, className, style, label, onExplode, onImplode, ref,
  trigger = 'hover', colors = DEFAULT_COLORS, colorMode = 'letter', color = 'currentColor',
  spread = 49, rotate = 0, duration = 1500, easing = 'cubic-bezier(.17,.67,0,1.34)',
  stagger = 0, pulseHold = 700, pulseOnMount = false, letterGap = 2, lineGap = 6,
}: ExplodingTextProps) {
  const layout = useMemo(() => layoutText(text, { letterGap, lineGap }), [text, letterGap, lineGap])
  const letterColors = useMemo(() => {
    let n = 0
    return layout.letters.map(l => (l.space ? '' : colors[n++ % colors.length]))
  }, [layout, colors])

  // Bursts belong to one layout; a new text starts assembled without a reset effect.
  const [state, setState] = useState<{ layout: TextLayout; bursts: (Burst[] | null)[] }>(
    () => ({ layout, bursts: layout.letters.map(() => null) }))
  const bursts = state.layout === layout ? state.bursts : layout.letters.map(() => null)

  // Latest props for the stable callbacks below, updated after each render.
  const opts = useRef({ layout, letterColors, colors, colorMode, spread, rotate, stagger, pulseHold })
  useLayoutEffect(() => {
    opts.current = { layout, letterColors, colors, colorMode, spread, rotate, stagger, pulseHold }
  })

  const timers = useRef(new Set<ReturnType<typeof setTimeout>>())
  useEffect(() => {
    const pending = timers.current
    return () => { pending.forEach(clearTimeout); pending.clear() }
  }, [])
  const later = useCallback((fn: () => void, ms: number) => {
    const t = setTimeout(() => { timers.current.delete(t); fn() }, ms)
    timers.current.add(t)
  }, [])

  /** Change one letter: `next` gets its current burst and returns the new one. */
  const update = useCallback((i: number, next: (cur: Burst[] | null) => Burst[] | null) => {
    setState(s => {
      const l = opts.current.layout
      const cur = s.layout === l ? s.bursts : l.letters.map(() => null)
      if (!l.letters[i] || l.letters[i].space) return s
      const value = next(cur[i])
      return value === cur[i] ? s : { layout: l, bursts: cur.map((b, j) => (j === i ? value : b)) }
    })
  }, [])

  const makeBurst = useCallback((i: number): Burst[] => {
    const o = opts.current
    const still = prefersReducedMotion()
    return o.layout.letters[i].squares.map(() => ({
      dx: still ? 0 : rand(-o.spread, o.spread),
      dy: still ? 0 : rand(-o.spread, o.spread),
      rotate: still || !o.rotate ? 0 : rand(-o.rotate, o.rotate),
      color: o.colorMode === 'pixel' ? o.colors[Math.floor(Math.random() * o.colors.length)] : o.letterColors[i],
    }))
  }, [])

  const explodeOne = useCallback((i: number) => update(i, cur => cur ?? makeBurst(i)), [update, makeBurst])
  const implodeOne = useCallback((i: number) => update(i, () => null), [update])

  const each = useCallback((index: number | undefined, fn: (i: number) => void) => {
    if (index !== undefined) return fn(index)
    const { layout: l, stagger: s } = opts.current
    l.letters.forEach((_, i) => (s ? later(() => fn(i), i * s) : fn(i)))
  }, [later])

  // onExplode / onImplode fire from an effect, after the change is on screen.
  const previous = useRef(bursts)
  useEffect(() => {
    const prev = previous.current
    previous.current = bursts
    if (prev.length !== bursts.length) return
    bursts.forEach((b, i) => {
      if (b && !prev[i]) onExplode?.(i, layout.letters[i].char)
      else if (!b && prev[i]) onImplode?.(i, layout.letters[i].char)
    })
  }, [bursts, layout, onExplode, onImplode])

  const api = useMemo<ExplodingTextHandle>(() => ({
    explode: index => each(index, explodeOne),
    implode: index => each(index, implodeOne),
    toggle: index => each(index, i => update(i, cur => (cur ? null : makeBurst(i)))),
    pulse: (index, hold) => each(index, i => {
      explodeOne(i)
      later(() => implodeOne(i), hold ?? opts.current.pulseHold)
    }),
  }), [each, explodeOne, implodeOne, update, makeBurst, later])
  useImperativeHandle(ref, () => api, [api])

  useEffect(() => { if (pulseOnMount) api.pulse() }, [pulseOnMount, api])

  const svgRef = useRef<SVGSVGElement>(null)
  useEffect(() => {
    if (trigger !== 'visible' || !svgRef.current || typeof IntersectionObserver === 'undefined') return
    const io = new IntersectionObserver(es => es.forEach(e => e.isIntersecting && api.pulse()), { threshold: 0.6 })
    io.observe(svgRef.current)
    return () => io.disconnect()
  }, [trigger, api])

  return (
    <svg ref={svgRef} viewBox={`0 0 ${layout.width + SQUARE} ${layout.height}`} role="img" aria-label={label ?? text}
         className={className} style={{ overflow: 'visible', ...style }}
         onPointerEnter={trigger === 'word' ? () => api.explode() : undefined}
         onPointerLeave={trigger === 'word' ? () => api.implode() : undefined}>
      {layout.letters.map((letter, i) => (
        <ExplodingLetter key={`${i}-${letter.char}`} letter={letter} burst={bursts[i] ?? null} restColor={color}
                         duration={duration} easing={easing}
                         onEnter={trigger === 'hover' ? () => explodeOne(i) : undefined}
                         onLeave={trigger === 'hover' ? () => implodeOne(i) : undefined}
                         onClick={trigger === 'click' ? () => api.toggle(i) : undefined} />
      ))}
    </svg>
  )
}
