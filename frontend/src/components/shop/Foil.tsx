import type { PointerEvent, ReactNode } from 'react'
import { place, reduced } from './foilTracking'

/** Wraps a card image; on foil finishes adds the sheen (E11 R5) and lets the pointer move it. */
export function Foil({ on, className = '', children }: { on: boolean; className?: string; children: ReactNode }) {
  if (!on) return <div className={className}>{children}</div>
  const move = (e: PointerEvent<HTMLDivElement>) => {
    if (!reduced()) place(e.currentTarget, e.clientX, e.clientY)
  }
  const leave = (e: PointerEvent<HTMLDivElement>) => { e.currentTarget.style.removeProperty('--fx'); e.currentTarget.style.removeProperty('--fy') }
  return <div className={`s7-foil ${className}`} onPointerMove={move} onPointerLeave={leave}>{children}</div>
}
