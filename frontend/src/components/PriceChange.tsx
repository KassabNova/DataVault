import { formatMXN } from '../services/money'

/** "▲ 4.2%" / "▼ 1.0%" next to a price; nothing when unchanged or unknown. */
export function PriceChange({ pct, className = '' }: { pct: number | null | undefined; className?: string }) {
  if (pct === null || pct === undefined || pct === 0) return null
  const up = pct > 0
  return (
    <span className={`${up ? 'text-green-600' : 'text-red-500'} ${className}`}>
      {up ? '▲' : '▼'} {Math.abs(pct).toFixed(1)}%
    </span>
  )
}

export function Price({ cents, round = false, className = '' }: { cents: number | null | undefined; round?: boolean; className?: string }) {
  return <span className={className}>{formatMXN(cents, { round })}</span>
}
