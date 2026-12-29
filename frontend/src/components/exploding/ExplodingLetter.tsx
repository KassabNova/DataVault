import { memo } from 'react'
import { SQUARE, type LetterLayout } from './font.ts'

/** Where one piece flies to when its letter explodes. */
export interface Burst { dx: number; dy: number; rotate: number; color: string }

interface Props {
  letter: LetterLayout
  /** null = assembled; otherwise one entry per square. */
  burst: Burst[] | null
  restColor: string
  duration: number
  easing: string
  onEnter?: () => void
  onLeave?: () => void
  onClick?: () => void
}

/** One letter: an invisible hit area plus its squares. Stateless; the parent decides when it explodes. */
function ExplodingLetter({ letter, burst, restColor, duration, easing, onEnter, onLeave, onClick }: Props) {
  const transition = `transform ${duration}ms ${easing}, fill ${duration}ms ${easing}`
  return (
    <g data-char={letter.char} data-exploded={burst ? '' : undefined}
       onPointerEnter={onEnter} onPointerLeave={onLeave} onClick={onClick}
       style={{ cursor: onClick ? 'pointer' : undefined }}>
      {/* Hit area so the gaps between pixels don't flicker the hover. */}
      <rect x={letter.x} y={letter.y} width={letter.width} height={letter.height} fill="transparent" pointerEvents="all" />
      {letter.squares.map((sq, i) => {
        const b = burst?.[i]
        return (
          <rect key={i} x={sq.x} y={sq.y} width={SQUARE} height={SQUARE} pointerEvents="none"
                style={{
                  fill: b ? b.color : restColor,
                  transform: b ? `translate(${b.dx}px, ${b.dy}px) rotate(${b.rotate}deg)` : undefined,
                  transformBox: 'fill-box', transformOrigin: 'center', transition,
                }} />
        )
      })}
    </g>
  )
}

export default memo(ExplodingLetter)
