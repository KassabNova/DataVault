import type { PointerEvent, ReactNode } from 'react'

const reduced = () => typeof window !== 'undefined' && window.matchMedia?.('(prefers-reduced-motion: reduce)').matches

/** Wraps a card image; on foil finishes adds the sheen (E11 R5) and lets the pointer move it. */
export function Foil({ on, className = '', children }: { on: boolean; className?: string; children: ReactNode }) {
  if (!on) return <div className={className}>{children}</div>
  const move = (e: PointerEvent<HTMLDivElement>) => {
    if (reduced()) return
    const r = e.currentTarget.getBoundingClientRect()
    e.currentTarget.style.setProperty('--fx', `${Math.round(((e.clientX - r.left) / r.width) * 100)}%`)
    e.currentTarget.style.setProperty('--fy', `${Math.round(((e.clientY - r.top) / r.height) * 100)}%`)
  }
  const leave = (e: PointerEvent<HTMLDivElement>) => { e.currentTarget.style.removeProperty('--fx'); e.currentTarget.style.removeProperty('--fy') }
  return <div className={`s7-foil ${className}`} onPointerMove={move} onPointerLeave={leave}>{children}</div>
}
