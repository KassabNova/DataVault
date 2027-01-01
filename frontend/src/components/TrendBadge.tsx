// E17 R3.4: the market's 4-week change next to a card in staff tables (▲ 12 % 4 sem). Staff only.
import type { Trends } from '../services/trends'

export function TrendBadge({ trends, cardId, finish }: { trends: Trends; cardId: string | null | undefined; finish: string | null | undefined }) {
  const row = cardId ? trends[`${cardId}|${finish || 'normal'}`] : undefined
  const v = row?.chg28_pct ?? row?.chg7_pct
  if (v == null) return null
  const weeks = row?.chg28_pct != null ? '4 sem' : '1 sem'
  return (
    <span className={`block text-[10px] ${v > 0 ? 'text-green-500' : v < 0 ? 'text-red-500' : 'text-gray-500'}`}
          title={`Cambio del precio de mercado en ${weeks === '4 sem' ? '4 semanas' : '1 semana'}`}>
      {v > 0 ? '▲' : v < 0 ? '▼' : '·'} {Math.abs(v)} % {weeks}
    </span>
  )
}
