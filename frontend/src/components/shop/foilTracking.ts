import type { PointerEvent } from 'react'

export const reduced = () => typeof window !== 'undefined' && window.matchMedia?.('(prefers-reduced-motion: reduce)').matches

export function place(el: HTMLElement, x: number, y: number) {
  const r = el.getBoundingClientRect()
  el.style.setProperty('--fx', `${Math.round(((x - r.left) / r.width) * 100)}%`)
  el.style.setProperty('--fy', `${Math.round(((y - r.top) / r.height) * 100)}%`)
}

/** For tiles whose stretched link covers the image: put these on the tile so the sheen still follows the pointer. */
export const foilTracking = {
  onPointerMove: (e: PointerEvent<HTMLElement>) => {
    const el = e.currentTarget.querySelector<HTMLElement>('.s7-foil')
    if (el && !reduced()) place(el, e.clientX, e.clientY)
  },
  onPointerLeave: (e: PointerEvent<HTMLElement>) => {
    const el = e.currentTarget.querySelector<HTMLElement>('.s7-foil')
    el?.style.removeProperty('--fx'); el?.style.removeProperty('--fy')
  },
}

