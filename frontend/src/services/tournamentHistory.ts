// E3 R10.1: a customer's tournaments.
import { useEffect, useState } from 'react'
import { api } from './api'

export interface HistoryRow {
  tournament_id: number; event_id: number; public_code: string | null; name: string; game_id: string; format: string | null
  starts_at: string; status: string; player_status: string; players: number | null; final_place: number | null
  record: { wins: number; losses: number; draws: number; points: number; rank: number } | null
  prize: { credit_cents: number; product_text: string | null } | null
}
export function useTournamentHistory(url: string) {
  const [rows, setRows] = useState<HistoryRow[] | null>(null)
  useEffect(() => { api.get<HistoryRow[]>(url).then(r => setRows(r.data)).catch(() => setRows([])) }, [url])
  return rows
}

