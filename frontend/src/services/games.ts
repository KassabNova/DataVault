import { useEffect, useState } from 'react'
import { api } from './api'

export interface GameOption { id: string; name: string; label: string }

/** Short labels for chips; full names come from the API. */
const SHORT: Record<string, string> = {
  mtg: 'MTG', pokemon: 'Pokémon', yugioh: 'Yu-Gi-Oh', lorcana: 'Lorcana', onepiece: 'One Piece',
  swu: 'Star Wars', fab: 'FaB', riftbound: 'Riftbound',
}
// Riftbound first (main game), then MTG, then the rest by name.
const ORDER = ['riftbound', 'mtg']

let cache: GameOption[] | null = null
let pending: Promise<GameOption[]> | null = null
const listeners = new Set<(g: GameOption[]) => void>()

function load(): Promise<GameOption[]> {
  pending ??= api.get('/public/catalog/games').then(r => {
    const games: GameOption[] = r.data.map((g: { id: string; name: string }) => ({ id: g.id, name: g.name, label: SHORT[g.id] ?? g.name }))
    games.sort((a, b) => {
      const ia = ORDER.indexOf(a.id), ib = ORDER.indexOf(b.id)
      if (ia !== -1 || ib !== -1) return (ia === -1 ? 99 : ia) - (ib === -1 ? 99 : ib)
      return a.label.localeCompare(b.label)
    })
    cache = games
    listeners.forEach(l => l(games))
    return games
  }).finally(() => { pending = null })
  return pending
}

/** Call after enabling or disabling a game so every page sees the change. */
export function refreshGames() { cache = null; return load() }

/** Enabled games (disabled ones are hidden from catalog, POS and scanner). */
export function useGames(): GameOption[] {
  const [games, setGames] = useState<GameOption[]>(cache ?? [])
  useEffect(() => {
    listeners.add(setGames)
    if (!cache) load().catch(() => {})
    return () => { listeners.delete(setGames) }
  }, [])
  return games
}
