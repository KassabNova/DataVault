// E17: market trend per card + finish for staff tables.
import { useEffect, useState } from 'react'
import { api } from './api'

export type Trends = Record<string, { chg7_pct: number | null; chg28_pct: number | null }>

/** One request for every card on the page; keys are `${card_id}|${finish}`. */
export function useTrends(cardIds: (string | null | undefined)[]): Trends {
  const ids = [...new Set(cardIds.filter((x): x is string => !!x))].sort().join(',')
  const [t, setT] = useState<Trends>({})
  useEffect(() => {
    if (!ids) return
    api.get<Trends>('/market/trends', { params: { card_ids: ids } }).then(r => setT(r.data)).catch(() => {})
  }, [ids])
  return t
}
